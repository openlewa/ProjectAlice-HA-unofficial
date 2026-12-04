"""
Persona Shell – AI Device Installer CLI.

Installs and manages the local AI voice stack (Ollama/Qwen, Whisper, Piper,
openWakeWord) on a Raspberry Pi 5 + AI HAT+ 2 or Radxa Dragon Q6A.
Home Assistant runs separately and connects to this device via Wyoming.

Usage:
    persona-installer                   # interactive menu
    python -m persona_installer
    persona-installer check             # ansible-playbook --syntax-check
    persona-installer prepare-boot      # write headless first-boot config
"""
from __future__ import annotations

import sys

import click
from InquirerPy import inquirer
from InquirerPy.base.control import Choice
from InquirerPy.separator import Separator

from persona_installer import __version__
from persona_installer.menus.boot_prep import menu_boot_prep
from persona_installer.menus.install import (
    menu_install,
    menu_model_selection,
    menu_update,
)
from persona_installer.menus.logs import menu_logs
from persona_installer.menus.manage import menu_reboot, menu_service, menu_wyoming_info
from persona_installer.menus.network import menu_connect, menu_discover
from persona_installer.state import Session
from persona_installer.utils import BANNER, BOARD_CHOICES, print_warn


@click.group(invoke_without_command=True)
@click.version_option(__version__, prog_name="persona-installer")
@click.pass_context
def main(ctx: click.Context) -> None:
    """Persona Shell AI Device Installer."""
    if ctx.invoked_subcommand is None:
        _run_menu_loop()


@main.command("check")
@click.argument("ansible_dir", required=False)
def cmd_check(ansible_dir: str | None) -> None:
    """Syntax-check the Ansible playbooks (ansible-playbook --syntax-check)."""
    from pathlib import Path
    from persona_installer.ansible_runner import AnsibleRunner

    session = Session()
    kwargs = {}
    if ansible_dir:
        kwargs["ansible_dir"] = Path(ansible_dir)
    runner = AnsibleRunner(session, **kwargs)
    rc = runner.syntax_check()
    sys.exit(rc)


@main.command("prepare-boot")
@click.option("--board", type=click.Choice(["rpi_hailo", "q6a_armbian"]),
              default=None, help="Target board.")
@click.option("--boot-path", default=None,
              help="Mounted boot partition (RPi) or rootfs (Armbian).")
@click.option("--image", "image_path", default=None,
              help="Disk image to write before flashing (.img or .img.xz). "
                   "RPi: FAT boot via losetup -P (root) or mtools. "
                   "Q6A: ext4 rootfs via losetup (root).")
@click.option("--rpi-release", default="auto",
              type=click.Choice(["auto", "trixie", "bookworm"]),
              help="Raspberry Pi OS boot method. auto: cloud-init when user-data "
                   "is on the boot partition, otherwise firstrun.sh. "
                   "trixie: cloud-init NoCloud (current). bookworm: firstrun.sh.")
@click.option("--hostname", default=None, help="Device hostname.")
@click.option("--username", default=None, help="SSH username.")
@click.option("--password", default=None, help="Login password.")
@click.option("--ssh-pubkey", default=None, help="SSH public key (inline string).")
@click.option("--wifi-ssid", default=None, help="Wi-Fi SSID.")
@click.option("--wifi-password", default=None, help="Wi-Fi password.")
@click.option("--wifi-country", default="DE", help="Wi-Fi country code (default: DE).")
@click.option("--locale", default="de_DE.UTF-8", help="Locale.")
@click.option("--timezone", default="Europe/Berlin", help="Timezone.")
@click.option("--non-interactive", is_flag=True, default=False,
              help="Fail if required args are missing instead of prompting.")
def cmd_prepare_boot(
    board, boot_path, image_path, rpi_release, hostname, username,
    password, ssh_pubkey, wifi_ssid, wifi_password,
    wifi_country, locale, timezone, non_interactive,
):
    """Write headless first-boot config to boot media.

    \b
    RPi (rpi_hailo) – mounted boot partition (Trixie cloud-init by default):
        persona-installer prepare-boot --board rpi_hailo --boot-path /mnt/rpi-boot \\
          --hostname persona-shell --username pi --password secret

    \b
    RPi – downloaded image (.img or .img.xz), before flashing:
        persona-installer prepare-boot --board rpi_hailo \\
          --image ~/Downloads/raspios.img.xz --password secret
        Root uses losetup -P. Without root, mtools (mcopy) writes the FAT
        boot partition at the sfdisk offset. Bookworm fallback:
        --rpi-release bookworm

    \b
    Armbian Q6A (q6a_armbian) – from mounted rootfs:
        persona-installer prepare-boot --board q6a_armbian --boot-path /mnt/armbian-rootfs \\
          --hostname persona-shell-q6a --username ubuntu --password secret

    \b
    Armbian Q6A – from .img file (requires root):
        sudo persona-installer prepare-boot --board q6a_armbian \\
          --image ~/Downloads/armbian-q6a-ufs.img --hostname persona-shell-q6a \\
          --username ubuntu --password secret
    """
    from pathlib import Path as _Path

    if non_interactive:
        # Validate required args
        if not board:
            raise click.UsageError("--board is required in --non-interactive mode.")
        if board == "rpi_hailo":
            if not boot_path and not image_path:
                raise click.UsageError("--boot-path or --image required for rpi_hailo.")
            if not password and not ssh_pubkey:
                raise click.UsageError("--password or --ssh-pubkey required.")
        else:  # q6a_armbian
            if not boot_path and not image_path:
                raise click.UsageError("--boot-path or --image required for q6a_armbian.")
            if not password and not ssh_pubkey:
                raise click.UsageError("--password or --ssh-pubkey required.")

    # Build a session and delegate to the interactive menu (which honours pre-set fields)
    session = Session()
    if board:
        session.board = board
    if username:
        session.user = username

    if non_interactive:
        # Non-interactive path: call boot_prep functions directly
        _run_non_interactive(
            board=board,
            boot_path=boot_path,
            image_path=image_path,
            rpi_release=rpi_release,
            hostname=hostname or ("persona-shell" if board == "rpi_hailo" else "persona-shell-q6a"),
            username=username or ("pi" if board == "rpi_hailo" else "ubuntu"),
            password=password,
            ssh_pubkey=ssh_pubkey,
            wifi_ssid=wifi_ssid,
            wifi_password=wifi_password,
            wifi_country=wifi_country,
            locale=locale,
            timezone=timezone,
        )
    else:
        menu_boot_prep(session)


def _run_non_interactive(
    board, boot_path, image_path, rpi_release,
    hostname, username, password, ssh_pubkey,
    wifi_ssid, wifi_password, wifi_country, locale, timezone,
) -> None:
    from pathlib import Path as _Path
    from persona_installer.boot_prep.rpi import prepare_rpi_boot
    from persona_installer.boot_prep.armbian import (
        write_armbian_autoconfig,
        write_armbian_autoconfig_to_image,
    )
    from persona_installer.utils import print_error, print_success

    try:
        if board == "rpi_hailo":
            written = prepare_rpi_boot(
                boot_path=_Path(boot_path) if boot_path else None,
                image_path=_Path(image_path) if image_path else None,
                release=rpi_release or "auto",
                hostname=hostname, username=username,
                password=password, ssh_pubkey=ssh_pubkey,
                wifi_ssid=wifi_ssid, wifi_password=wifi_password,
                wifi_country=wifi_country, locale=locale, timezone=timezone,
            )
        else:
            if image_path:
                written = write_armbian_autoconfig_to_image(
                    image_path=_Path(image_path),
                    hostname=hostname, root_password=password,
                    username=username, user_password=password,
                    ssh_pubkey=ssh_pubkey, wifi_ssid=wifi_ssid,
                    wifi_password=wifi_password, wifi_country=wifi_country,
                    locale=locale, timezone=timezone,
                )
            else:
                written = write_armbian_autoconfig(
                    rootfs_path=_Path(boot_path),
                    hostname=hostname, root_password=password,
                    username=username, user_password=password,
                    ssh_pubkey=ssh_pubkey, wifi_ssid=wifi_ssid,
                    wifi_password=wifi_password, wifi_country=wifi_country,
                    locale=locale, timezone=timezone,
                )
        for f in written:
            print_success(f"Written: {f}")
    except Exception as exc:
        print_error(str(exc))
        sys.exit(1)


# ── Main interactive loop ─────────────────────────────────────────────────


def _run_menu_loop() -> None:
    session = Session()
    while True:
        click.clear()
        click.secho(BANNER, fg="cyan")
        click.secho(f"  Version {__version__}", fg="bright_black")
        click.echo()

        status_color = "green" if session.connected else "red"
        click.secho(
            f"  Verbunden / Connected: {session.connected}  "
            f"({session.connection_label()})",
            fg=status_color,
        )
        if session.board:
            click.secho(
                f"  Board: {BOARD_CHOICES.get(session.board, session.board)}",
                fg="bright_black",
            )
        click.echo()

        action = inquirer.select(
            message="Was möchtest du tun? / What would you like to do?",
            default=None,
            max_height=24,
            choices=[
                Separator(line="\n── Netzwerk / Network ──────────────────────"),
                Choice(value="discover",      name="Geräte suchen / Discover devices"),
                Choice(value="connect",       name="Gerät verbinden / Connect to a device"),
                Separator(line="\n── Boot-Medium / Boot media ────────────────"),
                Choice(value="boot_prep",     name="Boot-Medium vorbereiten / Prepare boot media  (SSH headless)"),
                Separator(line="\n── KI-Stack / AI Stack ─────────────────────"),
                Choice(value="install",       name="KI-Stack installieren / Install AI voice stack"),
                Choice(value="update",        name="KI-Stack aktualisieren / Update AI stack"),
                Choice(value="models",        name="Modelle verwalten / Manage models"),
                Separator(line="\n── Dienst / Service ────────────────────────"),
                Choice(value="service",       name="KI-Stack Dienst / AI stack service (start/stop/restart)"),
                Choice(value="wyoming_info",  name="Wyoming-Verbindungsinfos / Wyoming connection info"),
                Choice(value="reboot",        name="Gerät neu starten / Reboot device"),
                Separator(line="\n── Protokolle / Logs ───────────────────────"),
                Choice(value="logs",          name="Protokolle anzeigen / View logs"),
                Separator(line="\n────────────────────────────────────────────"),
                Choice(value="exit",          name="Beenden / Exit"),
            ],
        ).execute()

        if action == "discover":
            menu_discover(session)
        elif action == "connect":
            menu_connect(session)
        elif action == "boot_prep":
            menu_boot_prep(session)
        elif action == "install":
            menu_install(session)
        elif action == "update":
            menu_update(session)
        elif action == "models":
            menu_model_selection(session)
        elif action == "service":
            menu_service(session)
        elif action == "wyoming_info":
            menu_wyoming_info(session)
        elif action == "reboot":
            menu_reboot(session)
        elif action == "logs":
            menu_logs(session)
        elif action == "exit":
            print_warn("Auf Wiedersehen / Goodbye!")
            sys.exit(0)

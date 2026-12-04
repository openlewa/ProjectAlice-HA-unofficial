"""
Boot media preparation menu (AliceCLI-style interactive prompts).

Writes the headless first-boot config to the mounted boot partition (RPi)
or rootfs (Armbian), so the device is reachable via SSH after first boot
without any manual interactive wizard.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import click
from InquirerPy import inquirer
from InquirerPy.base.control import Choice
from InquirerPy.validator import EmptyInputValidator

from persona_installer.boot_prep.armbian import (
    write_armbian_autoconfig,
    write_armbian_autoconfig_to_image,
)
from persona_installer.boot_prep.rpi import prepare_rpi_boot
from persona_installer.state import Session
from persona_installer.utils import (
    BOARD_CHOICES,
    print_error,
    print_info,
    print_success,
    print_warn,
)

_NO_EMPTY = "Darf nicht leer sein / Must not be empty"


def menu_boot_prep(session: Session) -> None:
    """Interactive boot media preparation flow."""
    click.clear()
    click.secho("  Boot-Medium vorbereiten / Prepare boot media", bold=True)
    click.echo()
    click.secho(
        "  Schreibt die Konfiguration für den ersten Start, damit das Gerät\n"
        "  ohne manuellen Login per SSH erreichbar ist.\n"
        "  Writes headless first-boot config so the device is reachable\n"
        "  via SSH without any interactive wizard.\n",
        fg="bright_black",
    )

    # ── Board selection ───────────────────────────────────────────────────
    if session.board:
        use_existing = inquirer.confirm(
            message=f"Board '{BOARD_CHOICES.get(session.board, session.board)}' verwenden? / Use existing board?",
            default=True,
        ).execute()
        if not use_existing:
            session.board = None

    if not session.board:
        board = inquirer.select(
            message="Ziel-Board / Target board:",
            choices=[
                Choice(value="rpi_hailo",   name=BOARD_CHOICES["rpi_hailo"]),
                Choice(value="q6a_armbian", name=BOARD_CHOICES["q6a_armbian"]),
                Choice(value=None,          name="Abbrechen / Cancel"),
            ],
        ).execute()
        if board is None:
            return
        session.board = board

    # ── Collect common settings ───────────────────────────────────────────
    hostname = inquirer.text(
        message="Hostname des Geräts / Device hostname:",
        default="persona-shell-rpi" if session.board == "rpi_hailo" else "persona-shell-q6a",
        validate=EmptyInputValidator(_NO_EMPTY),
    ).execute()

    username = inquirer.text(
        message="SSH-Benutzer / SSH username:",
        default="pi" if session.board == "rpi_hailo" else "ubuntu",
        validate=EmptyInputValidator(_NO_EMPTY),
    ).execute()
    session.user = username

    # Auth: password and/or SSH pubkey
    auth_method = inquirer.select(
        message="Authentifizierung / Authentication:",
        choices=[
            Choice(value="password", name="Passwort / Password"),
            Choice(value="pubkey",   name="SSH-Schlüssel / SSH public key"),
            Choice(value="both",     name="Beides / Both"),
        ],
    ).execute()

    password: str | None = None
    ssh_pubkey: str | None = None

    if auth_method in ("password", "both"):
        password = inquirer.secret(
            message="Passwort / Password:",
            transformer=lambda _: "••••••••",
        ).execute()

    if auth_method in ("pubkey", "both"):
        ssh_pubkey = inquirer.text(
            message="SSH-Schlüssel (Inhalt) / SSH public key (content):",
            instruction="  z.B. / e.g.: ssh-ed25519 AAAA...",
            validate=EmptyInputValidator(_NO_EMPTY),
        ).execute()

    # WiFi (optional)
    configure_wifi = inquirer.confirm(
        message="WLAN konfigurieren? / Configure Wi-Fi?",
        default=False,
    ).execute()

    wifi_ssid: str | None = None
    wifi_password: str | None = None
    wifi_country = "DE"

    if configure_wifi:
        wifi_ssid = inquirer.text(
            message="WLAN-Name / Wi-Fi SSID:",
            validate=EmptyInputValidator(_NO_EMPTY),
        ).execute()
        wifi_password = inquirer.secret(
            message="WLAN-Passwort / Wi-Fi password:",
            transformer=lambda _: "••••••••",
        ).execute()
        wifi_country = inquirer.text(
            message="Ländercode / Country code (ISO 3166, z.B. DE, GB, US):",
            default="DE",
        ).execute()

    # Locale / timezone
    locale = inquirer.text(
        message="Locale (z.B. de_DE.UTF-8 / en_US.UTF-8):",
        default="de_DE.UTF-8",
    ).execute()

    timezone = inquirer.text(
        message="Zeitzone / Timezone (z.B. Europe/Berlin):",
        default="Europe/Berlin",
    ).execute()

    # Board-specific: boot path / image path
    if session.board == "rpi_hailo":
        _handle_rpi(
            session=session,
            hostname=hostname,
            username=username,
            password=password,
            ssh_pubkey=ssh_pubkey,
            wifi_ssid=wifi_ssid,
            wifi_password=wifi_password,
            wifi_country=wifi_country,
            locale=locale,
            timezone=timezone,
        )
    else:
        _handle_armbian(
            session=session,
            hostname=hostname,
            username=username,
            password=password,
            ssh_pubkey=ssh_pubkey,
            wifi_ssid=wifi_ssid,
            wifi_password=wifi_password,
            wifi_country=wifi_country,
            locale=locale,
            timezone=timezone,
        )


# ── Board-specific handlers ───────────────────────────────────────────────


def _handle_rpi(
    session: Session,
    hostname: str,
    username: str,
    password: str | None,
    ssh_pubkey: str | None,
    wifi_ssid: str | None,
    wifi_password: str | None,
    wifi_country: str,
    locale: str,
    timezone: str,
) -> None:
    click.echo()
    click.secho(
        "  Trixie (aktuell): cloud-init (user-data, network-config, meta-data).\n"
        "  Bookworm / Trixie 2025-10-01: firstrun.sh. auto erkennt user-data.\n"
        "  Current Trixie uses cloud-init. auto selects it when user-data exists.\n",
        fg="bright_black",
    )
    release = inquirer.select(
        message="Raspberry Pi OS Stand / release:",
        choices=[
            {"name": "auto – cloud-init wenn user-data da ist, sonst firstrun.sh", "value": "auto"},
            {"name": "trixie – cloud-init NoCloud (aktuelles Image)", "value": "trixie"},
            {"name": "bookworm – firstrun.sh + userconf.txt", "value": "bookworm"},
        ],
        default="auto",
    ).execute()

    target_kind = inquirer.select(
        message="Ziel / Target:",
        choices=[
            {"name": "Bereits geflashte Karte – eingebundene Boot-Partition", "value": "mount"},
            {"name": "Heruntergeladenes Image (.img oder .img.xz), vor dem Flashen", "value": "image"},
        ],
        default="mount",
    ).execute()

    boot_path = None
    image_path = None
    if target_kind == "image":
        click.secho(
            "  Root: losetup -P hängt die FAT32-Bootpartition ein.\n"
            "  Ohne Root: mtools (mcopy) schreibt an den sfdisk-Offset.\n"
            "  .img.xz wird zuerst entpackt.\n",
            fg="yellow",
        )
        image_path = inquirer.filepath(
            message="Pfad zur .img oder .img.xz / Image path:",
        ).execute()
        if not Path(image_path).is_file():
            print_error(f"Datei nicht gefunden / File not found: {image_path}")
            click.pause("  [Enter]")
            return
    else:
        click.secho(
            "  Benötigte Partition: bootfs (FAT32, 1. Partition der SD-Karte).\n"
            "  Only the boot (FAT32) partition is needed – not rootfs.\n",
            fg="yellow",
        )
        boot_path = inquirer.filepath(
            message="Pfad zur eingebundenen Boot-Partition / Mounted boot partition path:",
            default="/mnt/rpi-boot",
        ).execute()
        if not Path(boot_path).is_dir():
            print_error(f"Verzeichnis nicht gefunden / Directory not found: {boot_path}")
            click.pause("  [Enter]")
            return

    click.echo()
    print_info("Schreibe Konfiguration / Writing config …")

    try:
        written = prepare_rpi_boot(
            boot_path=Path(boot_path) if boot_path else None,
            image_path=Path(image_path) if image_path else None,
            release=release,
            hostname=hostname,
            username=username,
            password=password,
            ssh_pubkey=ssh_pubkey,
            wifi_ssid=wifi_ssid,
            wifi_password=wifi_password,
            wifi_country=wifi_country,
            locale=locale,
            timezone=timezone,
        )
        for f in written:
            print_success(f"Geschrieben / Written: {f}")
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print_error(str(exc))
        click.pause("  [Enter]")
        return

    _print_rpi_next_steps(username, session)
    click.pause("  [Enter]")


def _handle_armbian(
    session: Session,
    hostname: str,
    username: str,
    password: str | None,
    ssh_pubkey: str | None,
    wifi_ssid: str | None,
    wifi_password: str | None,
    wifi_country: str,
    locale: str,
    timezone: str,
) -> None:
    click.echo()
    click.secho(
        "  Armbian schreibt /root/.not_logged_in_yet auf die rootfs-Partition.\n"
        "  Für den Q6A (UFS-Flash): Image VOR dem Flashen modifizieren.\n"
        "  Armbian writes /root/.not_logged_in_yet on the rootfs partition.\n"
        "  For Q6A (UFS flash): modify the image BEFORE flashing.\n",
        fg="bright_black",
    )

    path_method = inquirer.select(
        message="Zugriffsmethode / Access method:",
        choices=[
            Choice(
                value="mount",
                name="Eingebundene rootfs-Partition / Mounted rootfs partition (Pfad angeben / enter path)",
            ),
            Choice(
                value="image",
                name="Image-Datei (.img) automatisch einbinden / Auto-mount .img file (benötigt root / requires root)",
            ),
        ],
    ).execute()

    root_password = password  # for Armbian, root gets the same password
    user_password = password

    if path_method == "mount":
        click.secho(
            "\n  Rootfs-Partition einbinden, z.B.:\n"
            "    sudo mount /dev/sdb2 /mnt/armbian-rootfs\n"
            "  Dann den Pfad hier eingeben.\n",
            fg="bright_black",
        )
        rootfs_path = inquirer.filepath(
            message="Pfad zur eingebundenen rootfs-Partition / Mounted rootfs path:",
            default="/mnt/armbian-rootfs",
        ).execute()

        if not Path(rootfs_path).is_dir():
            print_error(f"Verzeichnis nicht gefunden / Directory not found: {rootfs_path}")
            click.pause("  [Enter]")
            return

        click.echo()
        print_info("Schreibe Konfiguration / Writing config …")
        try:
            written = write_armbian_autoconfig(
                rootfs_path=Path(rootfs_path),
                hostname=hostname,
                root_password=root_password,
                username=username,
                user_password=user_password,
                user_realname="Persona Shell",
                ssh_pubkey=ssh_pubkey,
                wifi_ssid=wifi_ssid,
                wifi_password=wifi_password,
                wifi_country=wifi_country,
                locale=locale,
                timezone=timezone,
            )
        except (FileNotFoundError, ValueError) as exc:
            print_error(str(exc))
            click.pause("  [Enter]")
            return

    else:  # image
        if os.geteuid() != 0:
            print_warn(
                "Root-Rechte erforderlich für losetup / Root required for losetup.\n"
                "Starte mit 'sudo persona-installer' oder benutze die Mount-Methode."
            )
            click.pause("  [Enter]")
            return

        image_path = inquirer.filepath(
            message="Pfad zum Armbian .img (muss -ufs Variante für Q6A sein) / Path to Armbian .img:",
            default=str(Path.home() / "Downloads"),
        ).execute()

        if not Path(image_path).exists():
            print_error(f"Image nicht gefunden / Image not found: {image_path}")
            click.pause("  [Enter]")
            return

        click.echo()
        print_info("Binde Image ein / Mounting image …")
        try:
            written = write_armbian_autoconfig_to_image(
                image_path=Path(image_path),
                hostname=hostname,
                root_password=root_password,
                username=username,
                user_password=user_password,
                user_realname="Persona Shell",
                ssh_pubkey=ssh_pubkey,
                wifi_ssid=wifi_ssid,
                wifi_password=wifi_password,
                wifi_country=wifi_country,
                locale=locale,
                timezone=timezone,
            )
        except (FileNotFoundError, ValueError, RuntimeError, OSError) as exc:
            print_error(str(exc))
            click.pause("  [Enter]")
            return

    for f in written:
        print_success(f"Geschrieben / Written: {f}")

    _print_armbian_next_steps(username, session)
    click.pause("  [Enter]")


# ── Next-step instructions ────────────────────────────────────────────────


def _print_rpi_next_steps(username: str, session: Session) -> None:
    click.echo()
    click.secho("  ── Nächste Schritte / Next steps ──", bold=True)
    click.echo(
        "  1. Image flashen oder Karte auswerfen / Flash the image or eject the card.\n"
        "     Raspberry Pi Imager: „Use custom“. Q6A nicht hier.\n"
        "  2. In Raspberry Pi 5 einsetzen und starten / Insert and power on.\n"
        "  3. Erster Start: cloud-init (Trixie) oder firstrun.sh (Bookworm), ~90s.\n"
        "     First boot applies cloud-init or firstrun.sh, about 90 seconds.\n"
        "  4. SSH-Verbindung testen / Test SSH connection:\n"
        f"       ssh {username}@<device-ip>\n"
        "  5. Dann Ansible-Provisionierung starten / Then run Ansible provisioning:\n"
        "       persona-installer  → KI-Stack installieren\n"
        "     oder / or:  install.sh --host=<device-ip> --board=rpi_hailo\n"
    )


def _print_armbian_next_steps(username: str, session: Session) -> None:
    click.echo()
    click.secho("  ── Nächste Schritte / Next steps ──", bold=True)
    click.echo(
        "  1. Image mit Armbian Imager im EDL-Modus flashen /\n"
        "     Flash image with Armbian Imager in EDL mode.\n"
        "     Docs: docs.radxa.com/en/dragon/q6a/other-system/armbian\n"
        "  2. Q6A starten / Power on the Q6A.\n"
        "  3. Warte ~2 Minuten (Armbian autoconfig läuft beim ersten Start) /\n"
        "     Wait ~2 minutes (autoconfig runs on first boot).\n"
        "  4. SSH-Verbindung testen / Test SSH:\n"
        f"       ssh {username}@<device-ip>\n"
        "  5. Dann Ansible-Provisionierung starten / Then run Ansible:\n"
        "       persona-installer  → KI-Stack installieren\n"
        "     oder / or:  install.sh --host=<device-ip> --board=q6a_armbian\n"
    )

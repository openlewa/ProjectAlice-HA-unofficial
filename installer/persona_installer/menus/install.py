"""Install and update menus."""
from __future__ import annotations

import click
from InquirerPy import inquirer
from InquirerPy.base.control import Choice
from InquirerPy.validator import EmptyInputValidator

from persona_installer.ansible_runner import AnsibleRunner
from persona_installer.state import Session
from persona_installer.utils import (
    HA_VERSION_CHOICES,
    OS_CHOICES,
    PERSONA_CHOICES,
    abort_if_not_connected,
    print_error,
    print_info,
    print_success,
    print_warn,
)

_NO_EMPTY = "Darf nicht leer sein / Must not be empty"


def _select_target_os(session: Session) -> bool:
    """
    Hard requirement: ask for the target OS before install.
    Returns False if the user aborted.
    """
    click.echo()
    click.secho("  ── Ziel-Betriebssystem / Target OS ──", bold=True)
    click.echo(
        "  Wähle das Betriebssystem des Zielgeräts. Die Wahl steuert\n"
        "  OS-spezifische Ansible-Rollen (Pakete, Docker-Methode, Benutzer).\n"
        "  Choose the target device's operating system. The selection drives\n"
        "  OS-specific Ansible roles (packages, Docker install path, users).\n"
    )

    target_os = inquirer.select(
        message="Betriebssystem / Operating system:",
        choices=[
            Choice(value="rpi_os",  name=OS_CHOICES["rpi_os"]),
            Choice(value="armbian", name=OS_CHOICES["armbian"]),
            Choice(value=None,      name="Abbrechen / Cancel"),
        ],
    ).execute()

    if target_os is None:
        return False

    session.target_os = target_os
    return True


def menu_install(session: Session) -> None:
    """Full install flow: OS selection → config collection → Ansible run."""
    click.clear()
    click.secho("  Persona Shell installieren / Install Persona Shell", bold=True)

    if abort_if_not_connected(session):
        return

    # ── Hard requirement: OS selection ──────────────────────────────────
    if not _select_target_os(session):
        return

    click.echo()
    click.secho("  ── Installationsmodus / Install mode ──", bold=True)

    install_mode = inquirer.select(
        message="Installationsmodus / Install mode:",
        choices=[
            Choice(
                value="full",
                name="Vollständig: Docker + Home Assistant + Persona Shell  "
                     "(Home Assistant noch nicht installiert / not yet installed)",
            ),
            Choice(
                value="integration_only",
                name="Nur Integration: Persona Shell in vorhandenes HA kopieren  "
                     "(Home Assistant läuft bereits / already running)",
            ),
        ],
    ).execute()

    # ── Home Assistant config directory ─────────────────────────────────
    if install_mode == "full":
        default_dir = "/home/pi/homeassistant" if session.target_os == "rpi_os" \
            else f"/home/{session.user}/homeassistant"
    else:
        default_dir = session.ha_config_dir

    ha_config_dir = inquirer.text(
        message="HA-Konfigurationsverzeichnis / HA config directory:",
        default=default_dir,
        validate=EmptyInputValidator(_NO_EMPTY),
    ).execute()
    session.ha_config_dir = ha_config_dir

    # ── Home Assistant version ───────────────────────────────────────────
    ha_version = inquirer.select(
        message="Home Assistant Version:",
        choices=[
            Choice(value=k, name=v) for k, v in HA_VERSION_CHOICES.items()
        ],
    ).execute()
    session.ha_version = ha_version

    # ── Persona selection ────────────────────────────────────────────────
    click.echo()
    click.secho("  ── Persona ──", bold=True)
    click.echo(
        "  Eine Persona ist ein Prompt-Paket mit eigenem Stil und Sätzen.\n"
        "  A persona is a prompt pack with its own style and sentences.\n"
    )
    initial_persona = inquirer.select(
        message="Standard-Persona / Default persona:",
        choices=[
            Choice(value=k, name=v) for k, v in PERSONA_CHOICES.items()
        ],
    ).execute()
    session.initial_persona = initial_persona

    # ── Containment Alarm Skill ──────────────────────────────────────────
    install_containment = inquirer.confirm(
        message=(
            "Containment Alarm Skill installieren? / Install Containment Alarm Skill?\n"
            "  (Sicherheits-Extension / Security extension)"
        ),
        default=True,
    ).execute()
    session.install_containment_skill = install_containment

    # ── Summary ──────────────────────────────────────────────────────────
    click.echo()
    click.secho("  ── Zusammenfassung / Summary ──", bold=True)
    _print_summary(session, install_mode)

    confirm = inquirer.confirm(
        message="Installation starten? / Start installation?",
        default=True,
    ).execute()

    if not confirm:
        print_warn("Installation abgebrochen / Installation cancelled.")
        click.pause("  [Enter]")
        return

    # ── Run Ansible ──────────────────────────────────────────────────────
    runner = AnsibleRunner(session)
    tags = "full" if install_mode == "full" else "integration"
    rc = _run_playbook_with_tags(runner, tags)
    if rc == 0:
        print_success("Installation abgeschlossen / Installation complete!")
    else:
        print_error(f"Ansible beendet mit Fehlercode {rc} / exited with error code {rc}.")

    click.pause("  [Enter]")


def menu_update(session: Session) -> None:
    """Update the Persona Shell integration on the target."""
    click.clear()
    click.secho("  Persona Shell aktualisieren / Update Persona Shell", bold=True)

    if abort_if_not_connected(session):
        return

    if not session.target_os:
        if not _select_target_os(session):
            return

    click.echo()
    print_info(f"Verbunden mit / Connected to: {session.connection_label()}")
    print_info(f"Betriebssystem / OS: {OS_CHOICES.get(session.target_os or '', session.target_os)}")

    confirm = inquirer.confirm(
        message="Persona Shell jetzt aktualisieren? / Update Persona Shell now?",
        default=True,
    ).execute()

    if not confirm:
        print_warn("Abgebrochen / Cancelled.")
        click.pause("  [Enter]")
        return

    runner = AnsibleRunner(session)
    rc = runner.run_update()
    if rc == 0:
        print_success("Aktualisierung abgeschlossen / Update complete!")
    else:
        print_error(f"Ansible Fehlercode {rc} / error code {rc}.")

    click.pause("  [Enter]")


# ── Helpers ──────────────────────────────────────────────────────────────


def _print_summary(session: Session, install_mode: str) -> None:
    rows = [
        ("Ziel / Target",                  session.connection_label()),
        ("Betriebssystem / OS",             OS_CHOICES.get(session.target_os or "", session.target_os or "?")),
        ("Installationsmodus / Mode",        install_mode),
        ("HA-Konfigurationsverz. / HA dir", session.ha_config_dir),
        ("HA Version",                       session.ha_version),
        ("Persona",                          PERSONA_CHOICES.get(session.initial_persona, session.initial_persona)),
        ("Containment Alarm Skill",          "ja / yes" if session.install_containment_skill else "nein / no"),
    ]
    for label, value in rows:
        click.echo(f"  {label:<42} {value}")
    click.echo()


def _run_playbook_with_tags(runner: AnsibleRunner, tags: str) -> int:
    """Temporarily patch extra-vars to include the right tags."""
    s = runner.session
    inventory_path = runner._write_inventory()

    import shutil
    binary = shutil.which("ansible-playbook") or "ansible-playbook"

    import subprocess, os
    playbook = str(runner.ansible_dir / "site.yml")
    evars = (
        f"target_os={s.target_os or 'rpi_os'} "
        f"ha_config_dir={s.ha_config_dir} "
        f"ha_version={s.ha_version} "
        f"initial_persona={s.initial_persona} "
        f"install_containment_skill={'true' if s.install_containment_skill else 'false'}"
    )
    cmd = [
        binary, playbook,
        "-i", str(inventory_path),
        "-e", evars,
        "--tags", tags,
        "--ask-become-pass",
    ]
    print_info("Führe aus / Running: " + " ".join(cmd))
    try:
        result = subprocess.run(
            cmd,
            cwd=str(runner.ansible_dir),
            env={**os.environ, "ANSIBLE_FORCE_COLOR": "1"},
        )
        return result.returncode
    except FileNotFoundError:
        print_error("ansible-playbook nicht gefunden / not found.")
        return 127
    finally:
        if inventory_path.exists():
            inventory_path.unlink(missing_ok=True)

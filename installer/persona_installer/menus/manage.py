"""AI voice stack service management menu."""
from __future__ import annotations

import click
from InquirerPy import inquirer
from InquirerPy.base.control import Choice

from persona_installer.ansible_runner import AnsibleRunner
from persona_installer.state import Session
from persona_installer.utils import (
    abort_if_not_connected,
    print_error,
    print_info,
    print_success,
)

# Native systemd units. ollama and hailo-ollama are optional; only units
# that are installed are touched.
_WYOMING_UNITS = (
    "wyoming-faster-whisper",
    "wyoming-piper",
    "wyoming-openwakeword",
)
_LLM_UNITS = ("ollama", "hailo-ollama")


def _systemctl(session: Session, action: str) -> int:
    units = " ".join(_WYOMING_UNITS + _LLM_UNITS)
    if action == "status":
        cmd = f"systemctl status {units} --no-pager || true"
    else:
        cmd = (
            "for u in "
            + " ".join(_WYOMING_UNITS + _LLM_UNITS)
            + f"; do systemctl cat \"$u\" >/dev/null 2>&1 && systemctl {action} \"$u\"; done"
        )
    return AnsibleRunner(session).run_adhoc("ansible.builtin.shell", cmd)


def menu_service(session: Session) -> None:
    """Start / stop / restart the AI voice stack."""
    click.clear()
    click.secho("  KI-Stack Dienst / AI Stack Service", bold=True)

    if abort_if_not_connected(session):
        return

    action = inquirer.select(
        message="Aktion / Action:",
        choices=[
            Choice(value="start",   name="Starten / Start"),
            Choice(value="stop",    name="Stoppen / Stop"),
            Choice(value="restart", name="Neu starten / Restart"),
            Choice(value="status",  name="Status anzeigen / Show status"),
            Choice(value=None,      name="Zurück / Back"),
        ],
    ).execute()

    if action is None:
        return

    rc = _systemctl(session, action)

    if rc == 0:
        print_success(f"Aktion '{action}' erfolgreich / successful.")
    else:
        print_error(f"Fehler / Error (exit code {rc}).")

    click.pause("  [Enter]")


def menu_wyoming_info(session: Session) -> None:
    """Display Wyoming connection strings for HA configuration."""
    click.clear()
    click.secho("  Wyoming-Verbindungsinfos für Home Assistant", bold=True)
    click.echo()

    if not session.host:
        print_error("Kein Host bekannt. / No host known. Connect to a device first.")
        click.pause("  [Enter]")
        return

    click.echo(
        "  Folgende Einträge in Home Assistant → Einstellungen →\n"
        "  Geräte & Dienste → Wyoming-Integration hinzufügen:\n\n"
        "  Add these in Home Assistant → Settings → Devices & Services\n"
        "  → Wyoming integration:\n"
    )
    click.secho(session.wyoming_info(), fg="green")
    click.echo()
    click.echo(
        "  Für Ollama: Home Assistant → Einstellungen → KI → Ollama\n"
        f"  URL: http://{session.host}:11434\n"
        f"  Modell: {session.ollama_model}"
    )

    click.pause("  [Enter]")


def menu_reboot(session: Session) -> None:
    """Reboot the target device."""
    click.clear()
    click.secho("  Gerät neu starten / Reboot device", bold=True)

    if abort_if_not_connected(session):
        return

    confirm = inquirer.confirm(
        message="Gerät wirklich neu starten? / Really reboot the device?",
        default=False,
    ).execute()

    if not confirm:
        return

    runner = AnsibleRunner(session)
    rc = runner.run_adhoc("ansible.builtin.shell", "sudo reboot")
    if rc == 0:
        print_success("Neustart eingeleitet / Reboot initiated.")
    else:
        print_error(f"Fehler / Error (exit code {rc}).")

    click.pause("  [Enter]")

"""Service management menu: start/stop/restart HA, reboot."""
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

_HA_SERVICE = "homeassistant"


def _adhoc_shell(session: Session, cmd: str) -> int:
    runner = AnsibleRunner(session)
    return runner.run_adhoc("ansible.builtin.shell", cmd)


def menu_service(session: Session) -> None:
    """Start / stop / restart Home Assistant service."""
    click.clear()
    click.secho("  Home Assistant Dienst / Service", bold=True)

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

    if action == "status":
        rc = _adhoc_shell(session, f"docker inspect {_HA_SERVICE} --format '{{{{.State.Status}}}}'")
    else:
        rc = _adhoc_shell(session, f"docker {action} {_HA_SERVICE}")

    if rc == 0:
        print_success(f"Aktion '{action}' erfolgreich / successful.")
    else:
        print_error(f"Fehler / Error (exit code {rc}).")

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

    rc = _adhoc_shell(session, "sudo reboot")
    if rc == 0:
        print_success("Neustart eingeleitet / Reboot initiated.")
    else:
        print_error(f"Fehler / Error (exit code {rc}).")

    click.pause("  [Enter]")

"""Log viewer menu."""
from __future__ import annotations

import click
from InquirerPy import inquirer
from InquirerPy.base.control import Choice

from persona_installer.ansible_runner import AnsibleRunner
from persona_installer.state import Session
from persona_installer.utils import abort_if_not_connected, print_info


def _stream_logs(session: Session, cmd: str) -> None:
    runner = AnsibleRunner(session)
    runner.run_adhoc("ansible.builtin.shell", cmd)


def menu_logs(session: Session) -> None:
    """Choose log source and display the last N lines."""
    click.clear()
    click.secho("  Protokolle / Logs", bold=True)

    if abort_if_not_connected(session):
        return

    source = inquirer.select(
        message="Protokollquelle / Log source:",
        choices=[
            Choice(value="ha",     name="Home Assistant (Docker Logs)"),
            Choice(value="system", name="System (journalctl)"),
            Choice(value=None,     name="Zurück / Back"),
        ],
    ).execute()

    if source is None:
        return

    lines_str = inquirer.text(
        message="Anzahl Zeilen / Number of lines:",
        default="100",
        validate=lambda v: v.isdigit() and int(v) > 0,
        invalid_message="Muss eine positive Zahl sein / Must be a positive number",
    ).execute()
    lines = int(lines_str)

    if source == "ha":
        cmd = f"docker logs homeassistant --tail {lines}"
    else:
        cmd = f"journalctl -n {lines} --no-pager"

    print_info("Hole Protokolle … / Fetching logs …")
    _stream_logs(session, cmd)

    click.pause("  [Enter]")

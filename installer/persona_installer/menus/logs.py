"""Log viewer for the AI voice stack services."""
from __future__ import annotations

import click
from InquirerPy import inquirer
from InquirerPy.base.control import Choice

from persona_installer.ansible_runner import AnsibleRunner
from persona_installer.state import Session
from persona_installer.utils import abort_if_not_connected, print_info


_UNIT = {
    "whisper": "wyoming-faster-whisper",
    "piper": "wyoming-piper",
    "openwakeword": "wyoming-openwakeword",
    "ollama": "ollama",
}


def menu_logs(session: Session) -> None:
    """Choose a service and stream its last N log lines."""
    click.clear()
    click.secho("  Protokolle / Logs", bold=True)

    if abort_if_not_connected(session):
        return

    source = inquirer.select(
        message="Dienst / Service:",
        choices=[
            Choice(value="whisper",     name="wyoming-faster-whisper  (STT)"),
            Choice(value="piper",       name="wyoming-piper            (TTS)"),
            Choice(value="openwakeword",name="wyoming-openwakeword     (Wake Word)"),
            Choice(value="ollama",      name="Ollama                   (LLM)"),
            Choice(value="system",      name="System (journalctl)"),
            Choice(value=None,          name="Zurück / Back"),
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

    if source == "system":
        cmd = f"journalctl -n {lines} --no-pager"
    elif source == "ollama":
        cmd = f"journalctl -u hailo-ollama -u ollama -n {lines} --no-pager"
    else:
        cmd = f"journalctl -u {_UNIT[source]} -n {lines} --no-pager"

    print_info("Hole Protokolle … / Fetching logs …")
    runner = AnsibleRunner(session)
    runner.run_adhoc("ansible.builtin.shell", cmd)

    click.pause("  [Enter]")

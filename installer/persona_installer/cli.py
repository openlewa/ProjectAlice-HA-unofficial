"""
Persona Shell Installer – interactive menu-driven CLI.

Usage:
    persona-installer          # from installed package
    python -m persona_installer
"""
from __future__ import annotations

import sys

import click
from InquirerPy import inquirer
from InquirerPy.base.control import Choice
from InquirerPy.separator import Separator

from persona_installer import __version__
from persona_installer.menus.install import menu_install, menu_update
from persona_installer.menus.logs import menu_logs
from persona_installer.menus.manage import menu_reboot, menu_service
from persona_installer.menus.network import menu_connect, menu_discover
from persona_installer.state import Session
from persona_installer.utils import BANNER, OS_CHOICES, print_info, print_warn


@click.group(invoke_without_command=True)
@click.version_option(__version__, prog_name="persona-installer")
@click.pass_context
def main(ctx: click.Context) -> None:
    """Persona Shell interactive installer."""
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
        if session.target_os:
            click.secho(
                f"  Betriebssystem / OS: {OS_CHOICES.get(session.target_os, session.target_os)}",
                fg="bright_black",
            )
        click.echo()

        action = inquirer.select(
            message="Was möchtest du tun? / What would you like to do?",
            default=None,
            max_height=20,
            choices=[
                Separator(line="\n── Netzwerk / Network ──────────────────"),
                Choice(value="discover", name="Geräte suchen / Discover devices on network"),
                Choice(value="connect",  name="Gerät verbinden / Connect to a device"),
                Separator(line="\n── Einrichten / Setup ──────────────────"),
                Choice(value="install",  name="Persona Shell installieren / Install Persona Shell"),
                Choice(value="update",   name="Persona Shell aktualisieren / Update Persona Shell"),
                Separator(line="\n── Dienst / Service ────────────────────"),
                Choice(value="service",  name="Home Assistant Dienst / Service (start/stop/restart)"),
                Choice(value="reboot",   name="Gerät neu starten / Reboot device"),
                Separator(line="\n── Protokolle / Logs ───────────────────"),
                Choice(value="logs",     name="Protokolle anzeigen / View logs"),
                Separator(line="\n───────────────────────────────────────"),
                Choice(value="exit",     name="Beenden / Exit"),
            ],
        ).execute()

        if action == "discover":
            menu_discover(session)
        elif action == "connect":
            menu_connect(session)
        elif action == "install":
            menu_install(session)
        elif action == "update":
            menu_update(session)
        elif action == "service":
            menu_service(session)
        elif action == "reboot":
            menu_reboot(session)
        elif action == "logs":
            menu_logs(session)
        elif action == "exit":
            print_warn("Auf Wiedersehen / Goodbye!")
            sys.exit(0)

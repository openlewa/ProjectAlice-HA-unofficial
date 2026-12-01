"""SSH reachability check and small helpers."""
from __future__ import annotations

import socket
import sys
from typing import Optional

import click


BANNER = r"""
  ____                                   ____  _          _ _
 |  _ \ ___ _ __ ___  ___  _ __   __ _ / ___|| |__   ___| | |
 | |_) / _ \ '__/ __|/ _ \| '_ \ / _` |\___ \| '_ \ / _ \ | |
 |  __/  __/ |  \__ \ (_) | | | | (_| | ___) | | | |  __/ | |
 |_|   \___|_|  |___/\___/|_| |_|\__,_||____/|_| |_|\___|_|_|

              Persona Shell – Installer
"""

OS_CHOICES = {
    "rpi_os": "Raspberry Pi OS (Bookworm / Bullseye 64-bit)",
    "armbian": "Armbian (Ubuntu / Debian, armhf / arm64)",
}

PERSONA_CHOICES = {
    "redqueen": "Red Queen / Alice  (Standard)",
    "takoma":   "Takoma             (geplant / planned)",
}

HA_VERSION_CHOICES = {
    "stable": "Stable  (empfohlen / recommended)",
    "beta":   "Beta",
}


def print_success(msg: str) -> None:
    click.secho(f"✓  {msg}", fg="green")


def print_error(msg: str) -> None:
    click.secho(f"✗  {msg}", fg="red", err=True)


def print_info(msg: str) -> None:
    click.secho(f"→  {msg}", fg="cyan")


def print_warn(msg: str) -> None:
    click.secho(f"!  {msg}", fg="yellow")


def probe_tcp(host: str, port: int = 22, timeout: float = 5.0) -> bool:
    """Return True if TCP port is reachable."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (OSError, socket.timeout):
        return False


def test_ssh(host: str, port: int, user: str, password: Optional[str],
             key_path: Optional[str]) -> tuple[bool, str]:
    """
    Attempt an SSH login; return (success, message).
    Uses paramiko only for the connectivity check; Ansible handles the real session.
    """
    try:
        import paramiko  # optional soft-dep at test time
    except ImportError:
        return False, "paramiko not installed – cannot verify SSH"

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        kwargs: dict = dict(hostname=host, port=port, username=user, timeout=10)
        if key_path:
            kwargs["key_filename"] = key_path
        elif password:
            kwargs["password"] = password
        client.connect(**kwargs)
        client.close()
        return True, "SSH connection successful"
    except paramiko.AuthenticationException:
        return False, "Authentication failed – check user/password/key"
    except paramiko.SSHException as exc:
        return False, f"SSH error: {exc}"
    except OSError as exc:
        return False, f"Network error: {exc}"


def abort_if_not_connected(session) -> bool:  # type: ignore[no-untyped-def]
    if not session.connected:
        print_error(
            "Kein Gerät verbunden. / No device connected.\n"
            "Bitte zuerst 'Gerät verbinden / Connect to device' wählen."
        )
        click.pause("  [Enter drücken / press Enter]")
        return True
    return False

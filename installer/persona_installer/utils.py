"""Shared helpers, constants, and SSH reachability check."""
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

              Persona Shell – KI-Gerät-Installer / AI Device Installer
"""

# ── Board catalogue ───────────────────────────────────────────────────────

BOARD_CHOICES: dict[str, str] = {
    "rpi_hailo":   "Raspberry Pi 5 + AI HAT+ 2  (Hailo-10H 40 TOPS, 8 GB, RPi OS)",
    "q6a_armbian": "Radxa Dragon Q6A             (QCS6490 / 12 GB, Armbian)",
}

BOARD_DEFAULT_USER: dict[str, str] = {
    "rpi_hailo":   "pi",
    "q6a_armbian": "ubuntu",
}

BOARD_DEFAULT_STACK_DIR: dict[str, str] = {
    "rpi_hailo":   "/home/pi/persona-voice-stack",
    "q6a_armbian": "/home/ubuntu/persona-voice-stack",
}

# ── LLM models ───────────────────────────────────────────────────────────

OLLAMA_MODELS: dict[str, str] = {
    "qwen2.5:0.5b": "Qwen 2.5 – 0.5B  (sehr klein / tiny, ~350 MB)",
    "qwen2.5:1.5b": "Qwen 2.5 – 1.5B  (empfohlen RPi 5 / recommended RPi 5, ~1 GB)",
    "qwen2.5:3b":   "Qwen 2.5 – 3B    (empfohlen Q6A / recommended Q6A, ~2 GB)",
    "qwen2.5:7b":   "Qwen 2.5 – 7B    (Q6A mit 12 GB / Q6A with 12 GB, ~4.7 GB)",
}

# ── Whisper models ───────────────────────────────────────────────────────

WHISPER_MODELS: dict[str, str] = {
    "tiny-int8":   "Tiny  int8  (schnellste / fastest, ~30 MB)",
    "base-int8":   "Base  int8  (gute Balance / good balance, ~74 MB)",
    "small-int8":  "Small int8  (besser / better accuracy, ~244 MB)",
    "medium-int8": "Medium int8 (beste / best accuracy, ~770 MB, langsam / slow on RPi)",
}

# ── Piper voices ──────────────────────────────────────────────────────────

PIPER_VOICES: dict[str, str] = {
    "de_DE-thorsten-low":    "Thorsten (DE, männlich / male, low quality)",
    "de_DE-thorsten-medium": "Thorsten (DE, männlich / male, medium quality)",
    "de_DE-eva_k-x_low":     "Eva K    (DE, weiblich / female, low quality)",
    "en_US-lessac-medium":   "Lessac   (EN, weiblich / female, medium quality)",
    "en_US-ryan-medium":     "Ryan     (EN, männlich / male, medium quality)",
}


# ── Print helpers ─────────────────────────────────────────────────────────

def print_success(msg: str) -> None:
    click.secho(f"✓  {msg}", fg="green")


def print_error(msg: str) -> None:
    click.secho(f"✗  {msg}", fg="red", err=True)


def print_info(msg: str) -> None:
    click.secho(f"→  {msg}", fg="cyan")


def print_warn(msg: str) -> None:
    click.secho(f"!  {msg}", fg="yellow")


# ── Network ───────────────────────────────────────────────────────────────

def probe_tcp(host: str, port: int = 22, timeout: float = 5.0) -> bool:
    """Return True if TCP port is reachable."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (OSError, socket.timeout):
        return False


def test_ssh(host: str, port: int, user: str, password: Optional[str],
             key_path: Optional[str]) -> tuple[bool, str]:
    """Attempt an SSH login; return (success, message)."""
    try:
        import paramiko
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
    """Print error and return True if no device is connected."""
    if not session.connected:
        print_error(
            "Kein Gerät verbunden. / No device connected.\n"
            "Bitte zuerst 'Gerät verbinden / Connect to device' wählen."
        )
        click.pause("  [Enter]")
        return True
    return False

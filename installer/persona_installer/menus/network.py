"""Network menu: discover and connect to target devices."""
from __future__ import annotations

import ipaddress
import socket
import subprocess
from pathlib import Path

import click
from InquirerPy import inquirer
from InquirerPy.validator import EmptyInputValidator

from persona_installer.state import Session
from persona_installer.utils import (
    OS_CHOICES,
    abort_if_not_connected,
    print_error,
    print_info,
    print_success,
    print_warn,
    probe_tcp,
    test_ssh,
)

_NO_EMPTY = "Darf nicht leer sein / Must not be empty"


def menu_connect(session: Session) -> None:
    """Interactively collect host, credentials and test SSH."""
    click.clear()
    click.secho("  Gerät verbinden / Connect to device", bold=True)
    click.echo()

    host = inquirer.text(
        message="IP-Adresse oder Hostname / IP address or hostname:",
        default=session.host or "",
        validate=EmptyInputValidator(_NO_EMPTY),
    ).execute()

    port_str = inquirer.text(
        message="SSH-Port:",
        default=str(session.port),
        validate=lambda v: v.isdigit() and 1 <= int(v) <= 65535,
        invalid_message="Muss eine Zahl 1-65535 sein / Must be a number 1-65535",
    ).execute()

    user = inquirer.text(
        message="SSH-Benutzer / SSH user:",
        default=session.user or "pi",
        validate=EmptyInputValidator(_NO_EMPTY),
    ).execute()

    auth_method = inquirer.select(
        message="Authentifizierung / Authentication:",
        choices=[
            "Passwort / Password",
            "SSH-Schlüsseldatei / SSH key file",
        ],
    ).execute()

    password: str | None = None
    key_path: str | None = None

    if auth_method.startswith("Passwort"):
        password = inquirer.secret(
            message="Passwort / Password:",
            transformer=lambda _: "••••••••",
        ).execute()
    else:
        key_path = inquirer.filepath(
            message="Pfad zur SSH-Schlüsseldatei / Path to SSH key file:",
            default=str(Path.home() / ".ssh" / "id_rsa"),
        ).execute()

    print_info(f"Teste Verbindung zu {host}:{port_str} …")

    if not probe_tcp(host, int(port_str)):
        print_error(f"TCP-Port {port_str} auf {host} nicht erreichbar / not reachable.")
        click.pause("  [Enter]")
        return

    ok, msg = test_ssh(host, int(port_str), user, password, key_path)
    if ok:
        session.host = host
        session.port = int(port_str)
        session.user = user
        session.password = password
        session.key_path = key_path
        session.connected = True
        print_success(msg)
    else:
        print_error(msg)
        session.connected = False

    click.pause("  [Enter]")


def menu_discover(session: Session) -> None:
    """
    Simple LAN scan: ping-sweep the /24 that the host interface sits on
    and show devices with open SSH port.

    This is best-effort only and requires the ``nmap`` or ``arp-scan``
    command to be available.  If neither is present we fall back to a
    quick socket scan of a /24 range.
    """
    click.clear()
    click.secho("  Geräte suchen / Discover devices", bold=True)
    click.echo()

    network = inquirer.text(
        message="Netzwerk / Network (z.B. / e.g. 192.168.1.0/24):",
        default="192.168.1.0/24",
    ).execute()

    try:
        net = ipaddress.IPv4Network(network, strict=False)
    except ValueError:
        print_error("Ungültiges Netzwerk / Invalid network")
        click.pause("  [Enter]")
        return

    print_info(f"Scanne {network} nach offenen SSH-Ports … (kann dauern / may take a while)")
    found: list[str] = []

    # Try nmap first (much faster)
    try:
        result = subprocess.run(
            ["nmap", "-p", "22", "--open", "-oG", "-", str(net)],
            capture_output=True, text=True, timeout=60,
        )
        for line in result.stdout.splitlines():
            if "22/open" in line:
                parts = line.split()
                if parts:
                    found.append(parts[1])
    except (FileNotFoundError, subprocess.TimeoutExpired):
        # Fallback: brute-force socket scan (slow for large ranges)
        print_warn("nmap nicht gefunden, falle auf Socket-Scan zurück … (langsam)")
        for host in net.hosts():
            if probe_tcp(str(host), 22, timeout=0.3):
                found.append(str(host))

    if not found:
        print_warn("Keine Geräte gefunden / No devices found.")
    else:
        click.echo()
        click.secho("Gefundene Geräte / Found devices:", fg="green")
        for h in found:
            click.echo(f"  • {h}")

        pick = inquirer.confirm(
            message="Gerät aus der Liste verbinden? / Connect to a device from the list?",
            default=True,
        ).execute()
        if pick:
            chosen = inquirer.select(
                message="Gerät auswählen / Select device:",
                choices=found,
            ).execute()
            session.host = chosen
            session.connected = False  # still need credentials
            print_info(f"Ziel-IP gesetzt auf {chosen}. Jetzt 'Verbinden' wählen.")

    click.pause("  [Enter]")

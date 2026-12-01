"""
Raspberry Pi OS Bookworm headless boot preparation.

Writes the following files to the FAT32 **boot partition** of a freshly
flashed Raspberry Pi OS Bookworm (or later) SD card, so the device is
reachable via SSH on first boot without any manual interactive setup.

Files written to <boot_path>/ (the mounted boot/firmware partition):
  ssh          – empty file; tells the OS to enable the SSH daemon
  userconf.txt – ``username:SHA-512-crypt-hash`` for user creation
  firstrun.sh  – runs at first boot; sets hostname, WiFi (NetworkManager),
                  locale, timezone, and optionally installs an SSH pubkey
  cmdline.txt  – existing file, modified to hook firstrun.sh via systemd.run

Sources:
  Raspberry Pi OS official headless docs (Bookworm):
    https://www.raspberrypi.com/documentation/computers/configuration.html#headless
  Sara Zan blog (2024-01): headless Bookworm without Imager (confirmed firstrun.sh
    + NetworkManager nmconnection approach):
    https://www.zansara.dev/posts/2024-01-06-raspberrypi-headless-bookworm-wifi-config/
  François Georgy (openssl passwd -6 for userconf.txt):
    https://francoisgeorgy.ch/lab/rpi/how-to-install-bookworm-in-pi-zero/
  Andreas Mausch (2024-08) – firstrun.sh mechanism reverse-engineered from Imager:
    https://andreas-mausch.de/blog/2024-08-31-single-board-computer-headless-setup/

Notes:
  • WiFi requires NetworkManager (default since Bookworm). The old
    wpa_supplicant.conf approach no longer works in Bookworm.
  • The ``firstrun.sh`` writes the WiFi .nmconnection file to rootfs at
    first boot, so only the boot (FAT32) partition needs to be mounted here.
  • The script removes itself and cleans up cmdline.txt after running once.
  • ``userconf.txt`` uses ``username:SHA-512-crypt-hash`` format; the hash is
    generated with ``openssl passwd -6``.
"""
from __future__ import annotations

import os
import subprocess
import uuid
from pathlib import Path
from typing import Optional


# Path suffix appended to cmdline.txt to trigger firstrun.sh
# (The boot partition is mounted at /boot/firmware/ on the running system.)
_CMDLINE_SUFFIX = (
    " systemd.run=/boot/firmware/firstrun.sh"
    " systemd.run_success_action=reboot"
    " systemd.unit=kernel-command-line.target"
)


def write_rpi_boot_config(
    boot_path: Path,
    *,
    hostname: str = "persona-shell",
    username: str = "pi",
    password: Optional[str] = None,
    ssh_pubkey: Optional[str] = None,
    wifi_ssid: Optional[str] = None,
    wifi_password: Optional[str] = None,
    wifi_country: str = "DE",
    locale: str = "de_DE.UTF-8",
    timezone: str = "Europe/Berlin",
    keymap: str = "de",
) -> list[str]:
    """
    Write headless-boot config to *boot_path* (mounted FAT32 boot partition).

    Returns a list of files written.

    Raises:
        FileNotFoundError: if boot_path does not exist.
        ValueError: if neither password nor ssh_pubkey is given.
    """
    boot_path = Path(boot_path)
    if not boot_path.is_dir():
        raise FileNotFoundError(f"Boot partition not found: {boot_path}")
    if not password and not ssh_pubkey:
        raise ValueError("Provide at least one of password or ssh_pubkey.")

    written: list[str] = []

    # 1. ssh (empty file) – enables SSH daemon on first boot
    _touch(boot_path / "ssh")
    written.append(str(boot_path / "ssh"))

    # 2. userconf.txt – creates the user account
    if password:
        pw_hash = _hash_password(password)
        (boot_path / "userconf.txt").write_text(f"{username}:{pw_hash}\n")
        written.append(str(boot_path / "userconf.txt"))

    # 3. firstrun.sh – runs at first boot to set hostname, WiFi, locale, pubkey
    firstrun = boot_path / "firstrun.sh"
    firstrun.write_text(
        _build_firstrun_sh(
            hostname=hostname,
            username=username,
            ssh_pubkey=ssh_pubkey,
            wifi_ssid=wifi_ssid,
            wifi_password=wifi_password,
            wifi_country=wifi_country,
            locale=locale,
            timezone=timezone,
            keymap=keymap,
        )
    )
    firstrun.chmod(0o755)
    written.append(str(firstrun))

    # 4. cmdline.txt – append systemd.run hook
    cmdline_path = boot_path / "cmdline.txt"
    if cmdline_path.exists():
        content = cmdline_path.read_text().rstrip()
        # Avoid duplicate entries
        if "systemd.run=/boot/firmware/firstrun.sh" not in content:
            cmdline_path.write_text(content + _CMDLINE_SUFFIX + "\n")
        written.append(str(cmdline_path))
    else:
        # Create a minimal cmdline.txt with the hook
        (boot_path / "cmdline.txt").write_text(
            "console=serial0,115200 console=tty1 rootfstype=ext4 fsck.repair=yes"
            f" rootwait quiet{_CMDLINE_SUFFIX}\n"
        )
        written.append(str(boot_path / "cmdline.txt"))

    return written


# ── Helpers ───────────────────────────────────────────────────────────────


def _touch(path: Path) -> None:
    path.touch(exist_ok=True)


def _hash_password(password: str) -> str:
    """Generate a SHA-512 crypt hash via ``openssl passwd -6``."""
    try:
        result = subprocess.run(
            ["openssl", "passwd", "-6", password],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        return result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        raise RuntimeError(
            "Cannot generate password hash: openssl not available. "
            "Install openssl or provide an SSH key instead."
        ) from exc


def _wifi_nmconnection(ssid: str, psk: str, country: str) -> str:
    """Return a NetworkManager .nmconnection file for WPA2 WiFi."""
    conn_uuid = str(uuid.uuid4())
    # Sanitize SSID for use as filename part
    return f"""\
[connection]
id=persona-shell-wifi
uuid={conn_uuid}
type=wifi
autoconnect=true

[wifi]
mode=infrastructure
ssid={ssid}

[wifi-security]
auth-alg=open
key-mgmt=wpa-psk
psk={psk}

[ipv4]
method=auto

[ipv6]
addr-gen-mode=default
method=auto

[proxy]
"""


def _build_firstrun_sh(
    hostname: str,
    username: str,
    ssh_pubkey: Optional[str],
    wifi_ssid: Optional[str],
    wifi_password: Optional[str],
    wifi_country: str,
    locale: str,
    timezone: str,
    keymap: str,
) -> str:
    """Return the contents of firstrun.sh."""

    wifi_block = ""
    if wifi_ssid and wifi_password:
        nmconn = _wifi_nmconnection(wifi_ssid, wifi_password, wifi_country)
        # Escape single quotes in the heredoc content
        nmconn_escaped = nmconn.replace("'", "'\\''")
        wifi_block = f"""\
# ── WiFi (NetworkManager) ─────────────────────────────────────────────────
mkdir -p /etc/NetworkManager/system-connections
cat > /etc/NetworkManager/system-connections/persona-shell-wifi.nmconnection << 'NMEOF'
{nmconn}NMEOF
chmod 600 /etc/NetworkManager/system-connections/persona-shell-wifi.nmconnection
chown root:root /etc/NetworkManager/system-connections/persona-shell-wifi.nmconnection
"""

    pubkey_block = ""
    if ssh_pubkey:
        pubkey_block = f"""\
# ── SSH pubkey ────────────────────────────────────────────────────────────
SSH_DIR="/home/{username}/.ssh"
mkdir -p "$SSH_DIR"
echo '{ssh_pubkey}' >> "$SSH_DIR/authorized_keys"
chmod 700 "$SSH_DIR"
chmod 600 "$SSH_DIR/authorized_keys"
chown -R {username}:{username} "$SSH_DIR"
# Also add for root
mkdir -p /root/.ssh
echo '{ssh_pubkey}' >> /root/.ssh/authorized_keys
chmod 700 /root/.ssh && chmod 600 /root/.ssh/authorized_keys
"""

    return f"""\
#!/bin/bash
# Persona Shell – Raspberry Pi OS Bookworm first-boot setup
# Generated by persona-installer; runs once via systemd.run, then removes itself.
# Source: https://www.zansara.dev/posts/2024-01-06-raspberrypi-headless-bookworm-wifi-config/
set +e

# ── Hostname ──────────────────────────────────────────────────────────────
CURRENT_HOSTNAME=$(cat /etc/hostname | tr -d ' \\t\\n\\r')
if [ -f /usr/lib/raspberrypi-sys-mods/imager_custom ]; then
    /usr/lib/raspberrypi-sys-mods/imager_custom set_hostname '{hostname}'
else
    echo '{hostname}' > /etc/hostname
    sed -i "s/127.0.1.1.*$CURRENT_HOSTNAME/127.0.1.1\\t{hostname}/g" /etc/hosts
fi

# ── SSH ───────────────────────────────────────────────────────────────────
if [ -f /usr/lib/raspberrypi-sys-mods/imager_custom ]; then
    /usr/lib/raspberrypi-sys-mods/imager_custom enable_ssh
else
    systemctl enable ssh 2>/dev/null || systemctl enable sshd 2>/dev/null || true
fi

{wifi_block}
{pubkey_block}
# ── Locale ────────────────────────────────────────────────────────────────
sed -i "s/^# {locale}/{locale}/" /etc/locale.gen 2>/dev/null || true
locale-gen 2>/dev/null || true
update-locale LANG="{locale}" 2>/dev/null || true
localectl set-locale LANG="{locale}" 2>/dev/null || true
localectl set-keymap "{keymap}" 2>/dev/null || true

# ── Timezone ─────────────────────────────────────────────────────────────
timedatectl set-timezone '{timezone}' 2>/dev/null || \\
    ln -sf /usr/share/zoneinfo/{timezone} /etc/localtime || true

# ── Cleanup – run only once ───────────────────────────────────────────────
rm -f /boot/firmware/firstrun.sh
sed -i 's| systemd.run.*||g' /boot/firmware/cmdline.txt

exit 0
"""

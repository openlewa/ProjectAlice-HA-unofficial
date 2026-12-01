"""
Armbian autoconfig preset generator for headless first-boot setup.

Writes ``/root/.not_logged_in_yet`` on the Armbian rootfs so the
interactive first-boot wizard is skipped and SSH is reachable immediately
after boot with the configured credentials.

The preset file uses PRESET_* environment variables consumed by Armbian's
``armbian-firstrun`` service (``/usr/lib/armbian/armbian-firstrun``).

Sources:
  Armbian autoconfig docs (official):
    https://docs.armbian.com/user-guide/autoconfig/
  PRESET_* variable names from docs table (key="value" format confirmed).

For the Radxa Dragon Q6A (UFS flash via Armbian Imager + EDL):
  The rootfs is on the internal UFS flash. Two supported workflows:

  A. BEFORE flashing – preferred:
     Loop-mount the downloaded .img file, mount the rootfs partition,
     write the preset, unmount, then flash the modified .img.
     Use ``write_armbian_autoconfig(rootfs_path=<mount>)`` directly, or
     the ``--image`` flag in the CLI to auto-mount (requires root/losetup).

  B. AFTER flashing – mount via USB/SD if the board supports it,
     or if the board exposes the rootfs over USB storage mode.
     Write preset to ``/root/.not_logged_in_yet`` on that mount.

Additional feature:
  Armbian executes ``/root/provisioning.sh`` once after the first
  successful login (automated or manual). We optionally write this script
  to run Ansible locally (for --mode=local) or leave it empty.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from typing import Optional


_PRESET_FILE = "root/.not_logged_in_yet"


def write_armbian_autoconfig(
    rootfs_path: Path,
    *,
    hostname: str = "persona-shell-q6a",
    root_password: Optional[str] = None,
    username: str = "ubuntu",
    user_password: Optional[str] = None,
    user_realname: str = "Persona Shell",
    ssh_pubkey: Optional[str] = None,
    wifi_ssid: Optional[str] = None,
    wifi_password: Optional[str] = None,
    wifi_country: str = "DE",
    locale: str = "de_DE.UTF-8",
    timezone: str = "Europe/Berlin",
) -> list[str]:
    """
    Write Armbian autoconfig preset to *rootfs_path*.

    *rootfs_path* must be the path to the mounted Armbian rootfs (the ext4
    partition, not the boot partition).

    Returns a list of files written.

    Raises:
        FileNotFoundError: if rootfs_path does not exist or is not a directory.
        ValueError: if neither root_password nor user_password is set
                    (required for unattended first boot).
    """
    rootfs_path = Path(rootfs_path)
    if not rootfs_path.is_dir():
        raise FileNotFoundError(f"Rootfs path not found: {rootfs_path}")
    if not root_password and not user_password:
        raise ValueError(
            "At least one of root_password or user_password must be set "
            "for unattended Armbian first boot."
        )

    written: list[str] = []

    # ── PRESET_* file ─────────────────────────────────────────────────────
    preset_path = rootfs_path / _PRESET_FILE
    preset_path.parent.mkdir(parents=True, exist_ok=True)
    preset_path.write_text(_build_preset(
        hostname=hostname,
        root_password=root_password,
        username=username,
        user_password=user_password,
        user_realname=user_realname,
        wifi_ssid=wifi_ssid,
        wifi_password=wifi_password,
        wifi_country=wifi_country,
        locale=locale,
        timezone=timezone,
    ))
    written.append(str(preset_path))

    # ── SSH pubkey ─────────────────────────────────────────────────────────
    # PRESET_ROOT_KEY / PRESET_USER_KEY expect URLs; we write directly.
    if ssh_pubkey:
        for user, home in [("root", rootfs_path / "root"),
                           (username, rootfs_path / "home" / username)]:
            ssh_dir = home / ".ssh"
            ssh_dir.mkdir(parents=True, exist_ok=True)
            ak = ssh_dir / "authorized_keys"
            # Append (do not overwrite existing keys)
            with ak.open("a") as f:
                f.write(ssh_pubkey.strip() + "\n")
            ak.chmod(0o600)
            ssh_dir.chmod(0o700)
            written.append(str(ak))

    return written


def write_armbian_autoconfig_to_image(
    image_path: Path,
    **kwargs,
) -> list[str]:
    """
    Loop-mount *image_path*, find the rootfs partition, write the preset,
    then unmount.  Requires root (losetup).

    All additional keyword arguments are passed to ``write_armbian_autoconfig``.

    Returns list of files written (paths relative to the loop-mounted rootfs).
    """
    image_path = Path(image_path)
    if not image_path.exists():
        raise FileNotFoundError(f"Image not found: {image_path}")

    mount_dir = Path(tempfile.mkdtemp(prefix="persona_armbian_mount_"))
    loop_dev: Optional[str] = None

    try:
        # Set up loop device with partition scanning
        result = subprocess.run(
            ["losetup", "--find", "--show", "--partscan", str(image_path)],
            capture_output=True, text=True, check=True,
        )
        loop_dev = result.stdout.strip()

        # Find rootfs partition (p2 on typical Armbian, fallback to p1)
        root_part = loop_dev + "p2"
        if not Path(root_part).exists():
            root_part = loop_dev + "p1"
        if not Path(root_part).exists():
            raise RuntimeError(f"Cannot find rootfs partition on {loop_dev}")

        subprocess.run(["mount", root_part, str(mount_dir)], check=True)
        written = write_armbian_autoconfig(mount_dir, **kwargs)
        return written

    finally:
        subprocess.run(["umount", str(mount_dir)], check=False)
        if loop_dev:
            subprocess.run(["losetup", "-d", loop_dev], check=False)
        try:
            mount_dir.rmdir()
        except OSError:
            pass


# ── Helpers ───────────────────────────────────────────────────────────────


def _build_preset(
    hostname: str,
    root_password: Optional[str],
    username: str,
    user_password: Optional[str],
    user_realname: str,
    wifi_ssid: Optional[str],
    wifi_password: Optional[str],
    wifi_country: str,
    locale: str,
    timezone: str,
) -> str:
    lines = [
        "# /root/.not_logged_in_yet",
        "# Armbian autoconfig preset – generated by persona-installer",
        "# Source: https://docs.armbian.com/user-guide/autoconfig/",
        "#",
        "# Network",
        'PRESET_NET_CHANGE_DEFAULTS="1"',
    ]

    if wifi_ssid and wifi_password:
        lines += [
            'PRESET_NET_WIFI_ENABLED="1"',
            f'PRESET_NET_WIFI_SSID="{wifi_ssid}"',
            f'PRESET_NET_WIFI_KEY="{wifi_password}"',
            f'PRESET_NET_WIFI_COUNTRYCODE="{wifi_country}"',
            'PRESET_CONNECT_WIRELESS="n"',
        ]
    else:
        lines += [
            'PRESET_NET_ETHERNET_ENABLED="1"',
        ]

    lines += [
        "#",
        "# System",
        f'PRESET_LOCALE="{locale}"',
        f'PRESET_TIMEZONE="{timezone}"',
        f'PRESET_HOSTNAME="{hostname}"',
    ]

    if root_password:
        lines += [
            "#",
            "# Root",
            f'PRESET_ROOT_PASSWORD="{root_password}"',
        ]

    if username and user_password:
        lines += [
            "#",
            "# User",
            f'PRESET_USER_NAME="{username}"',
            f'PRESET_USER_PASSWORD="{user_password}"',
            f'PRESET_DEFAULT_REALNAME="{user_realname}"',
            'PRESET_USER_SHELL="bash"',
        ]

    return "\n".join(lines) + "\n"

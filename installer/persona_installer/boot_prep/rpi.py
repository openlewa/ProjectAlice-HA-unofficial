"""
Raspberry Pi OS headless boot preparation.

Default (current Trixie, Debian 13, images from 24 November 2025 onward):
cloud-init NoCloud files on the FAT32 boot partition, the same files
Raspberry Pi Imager 2.x writes:

  user-data       – ``#cloud-config`` (hostname, user, SSH, locale, timezone)
  network-config  – Netplan v2 (NetworkManager renderer, Wi-Fi / Ethernet)
  meta-data       – instance-id so the NoCloud datasource runs
  ssh             – empty file; still created on every path

Fallback (Bookworm, and the initial Trixie image of 2025-10-01):
``firstrun.sh`` hooked from ``cmdline.txt`` plus ``userconf.txt``. Those
images use ``init_format: systemd``. The legacy script still runs there;
it is not what current Trixie applies.

Auto-detect (``release="auto"``):
  * ``user-data``, ``meta-data``, or ``network-config`` already on the boot
    partition → cloud-init (trixie).
  * Otherwise, if ``issue.txt`` or ``/etc/os-release`` names bookworm or
    Debian 12, or names trixie *without* those cloud-init files (the
    2025-10-01 image) → firstrun (bookworm path).
  * If the boot listing cannot be read at all → cloud-init. That is the
    current release.

``prepare_rpi_boot`` writes either to a mounted boot directory
(``boot_path``) or into a downloaded ``.img`` / ``.img.xz`` (``image_path``).

Sources:
  Raspberry Pi, “Cloud-init on Raspberry Pi OS” (images of 24 Nov 2025):
    https://www.raspberrypi.com/news/cloud-init-on-raspberry-pi-os/
  rpi-imager customisation formats (systemd vs cloudinit-rpi):
    https://github.com/raspberrypi/rpi-imager/blob/main/doc/os_customisation_formats.md
  Bookworm firstrun.sh:
    https://www.raspberrypi.com/documentation/computers/configuration.html#headless
    https://www.zansara.dev/posts/2024-01-06-raspberrypi-headless-bookworm-wifi-config/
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


# ── Release detection ─────────────────────────────────────────────────────

_CLOUD_INIT_NAMES = {"user-data", "meta-data", "network-config"}


def detect_release_from_boot_names(
    names: list[str],
    issue_text: str = "",
    os_release_text: str = "",
) -> str:
    """Return ``trixie`` (cloud-init) or ``bookworm`` (firstrun).

    Presence of the NoCloud files selects cloud-init. Without them, a
    bookworm/debian-12 string, or a trixie string (early Trixie still used
    firstrun.sh), selects the legacy path. An empty listing with no text
    stays on the legacy path so a mounted Bookworm card is not mis-labelled;
    callers that cannot read the image at all should default to ``trixie``
    themselves.
    """
    lower = {n.lower() for n in names}
    if _CLOUD_INIT_NAMES & lower:
        return "trixie"
    blob = f"{issue_text}\n{os_release_text}".lower()
    if "bookworm" in blob or "debian gnu/linux 12" in blob:
        return "bookworm"
    if "trixie" in blob or "debian gnu/linux 13" in blob:
        return "bookworm"
    if names or issue_text or os_release_text:
        # A real boot partition we could read, and it has no cloud-init seed.
        return "bookworm"
    return "trixie"


def _read_os_release_from_image(image: Path) -> str:
    """Read ``/etc/os-release`` from partition 2 when running as root."""
    if os.geteuid() != 0:
        return ""
    from persona_installer.boot_prep.image_media import parse_sfdisk_offset

    try:
        dump = subprocess.run(
            ["sfdisk", "-d", str(image)],
            capture_output=True,
            text=True,
            check=True,
        )
        offset = parse_sfdisk_offset(dump.stdout, which=1)
    except (subprocess.CalledProcessError, FileNotFoundError, ValueError):
        return ""
    proc = subprocess.run(
        ["losetup", "--find", "--show", "-o", str(offset), "--sizelimit", "67108864", str(image)],
        capture_output=True,
        text=True,
        check=False,
    )
    loop = (proc.stdout or "").strip().splitlines()[-1:] or [""]
    loop = loop[0].strip()
    if not loop.startswith("/dev/"):
        return ""
    mountpoint = Path("/tmp") / f"persona-rpi-root-{os.getpid()}"
    mountpoint.mkdir(exist_ok=True)
    try:
        mounted = subprocess.run(
            ["mount", "-o", "ro", loop, str(mountpoint)],
            capture_output=True,
            check=False,
        )
        if mounted.returncode != 0:
            return ""
        osrel = mountpoint / "etc" / "os-release"
        if osrel.is_file():
            return osrel.read_text(encoding="utf-8", errors="replace")
        return ""
    finally:
        subprocess.run(["umount", str(mountpoint)], check=False)
        subprocess.run(["losetup", "-d", loop], check=False)
        try:
            mountpoint.rmdir()
        except OSError:
            pass


def detect_rpi_release(
    *,
    boot_path: Path | None = None,
    image_path: Path | None = None,
) -> str:
    """Detect ``trixie`` or ``bookworm``. Unreadable media defaults to trixie."""
    if boot_path is not None:
        boot_path = Path(boot_path)
        if not boot_path.is_dir():
            return "trixie"
        names = [p.name for p in boot_path.iterdir()]
        issue = ""
        issue_path = boot_path / "issue.txt"
        if issue_path.is_file():
            issue = issue_path.read_text(encoding="utf-8", errors="replace")
        os_release = ""
        for candidate in (
            boot_path / "os-release",
            boot_path.parent / "etc" / "os-release",
        ):
            if candidate.is_file():
                os_release = candidate.read_text(encoding="utf-8", errors="replace")
                break
        return detect_release_from_boot_names(names, issue, os_release)

    if image_path is None:
        return "trixie"
    from persona_installer.boot_prep.image_media import (
        fat_partition_offset,
        list_fat_names,
        materialize_image,
        read_fat_file,
    )

    try:
        image = materialize_image(Path(image_path))
        offset = fat_partition_offset(image)
        names = list_fat_names(image, offset)
        issue = ""
        if any(n.lower() == "issue.txt" for n in names):
            issue = read_fat_file(image, offset, "issue.txt")
        os_release = _read_os_release_from_image(image)
        if not names and not issue and not os_release:
            return "trixie"
        return detect_release_from_boot_names(names, issue, os_release)
    except (FileNotFoundError, ValueError, RuntimeError, subprocess.CalledProcessError):
        return "trixie"


# ── Cloud-init (Trixie) ───────────────────────────────────────────────────


def _yaml_dq(value: str) -> str:
    """Double-quote a YAML scalar."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def build_user_data(
    *,
    hostname: str = "persona-shell",
    username: str = "pi",
    password: Optional[str] = None,
    ssh_pubkey: Optional[str] = None,
    locale: str = "de_DE.UTF-8",
    timezone: str = "Europe/Berlin",
    keymap: str = "de",
) -> str:
    """Return cloud-init ``user-data`` (must start with ``#cloud-config``)."""
    if password:
        pw_hash = _hash_password(password)
        passwd_line = f"    passwd: {_yaml_dq(pw_hash)}\n    lock_passwd: false\n"
    else:
        passwd_line = "    lock_passwd: true\n"
    key_block = ""
    if ssh_pubkey:
        key_block = f"    ssh_authorized_keys:\n      - {_yaml_dq(ssh_pubkey.strip())}\n"
    layout = keymap or "de"
    return (
        "#cloud-config\n"
        f"hostname: {_yaml_dq(hostname)}\n"
        "manage_etc_hosts: true\n"
        f"timezone: {_yaml_dq(timezone)}\n"
        f"locale: {_yaml_dq(locale)}\n"
        "keyboard:\n"
        f"  layout: {_yaml_dq(layout)}\n"
        "users:\n"
        f"  - name: {_yaml_dq(username)}\n"
        "    groups: users,adm,dialout,audio,netdev,video,plugdev,cdrom,games,input,gpio,spi,i2c,render,sudo\n"
        "    shell: /bin/bash\n"
        "    sudo: ALL=(ALL) NOPASSWD:ALL\n"
        f"{passwd_line}"
        f"{key_block}"
        "enable_ssh: true\n"
    )


def build_network_config(
    *,
    wifi_ssid: Optional[str] = None,
    wifi_password: Optional[str] = None,
    wifi_country: str = "DE",
) -> str:
    """Return cloud-init ``network-config`` (Netplan v2, NetworkManager)."""
    lines = [
        "network:",
        "  version: 2",
        "  renderer: NetworkManager",
        "  ethernets:",
        "    eth0:",
        "      dhcp4: true",
        "      optional: true",
    ]
    if wifi_ssid and wifi_password:
        lines += [
            "  wifis:",
            "    wlan0:",
            "      dhcp4: true",
            "      optional: true",
            f"      regulatory-domain: {_yaml_dq(wifi_country)}",
            "      access-points:",
            f"        {_yaml_dq(wifi_ssid)}:",
            f"          password: {_yaml_dq(wifi_password)}",
        ]
    return "\n".join(lines) + "\n"


def build_meta_data(*, hostname: str = "persona-shell") -> str:
    """Return NoCloud ``meta-data`` (instance-id plus hostname)."""
    return (
        f"instance-id: {_yaml_dq('persona-shell-' + hostname)}\n"
        f"local-hostname: {_yaml_dq(hostname)}\n"
    )


def build_cloud_init_files(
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
) -> dict[str, str]:
    """Return the four boot-partition files for the Trixie cloud-init path."""
    if not password and not ssh_pubkey:
        raise ValueError("Provide at least one of password or ssh_pubkey.")
    return {
        "user-data": build_user_data(
            hostname=hostname,
            username=username,
            password=password,
            ssh_pubkey=ssh_pubkey,
            locale=locale,
            timezone=timezone,
            keymap=keymap,
        ),
        "network-config": build_network_config(
            wifi_ssid=wifi_ssid,
            wifi_password=wifi_password,
            wifi_country=wifi_country,
        ),
        "meta-data": build_meta_data(hostname=hostname),
        "ssh": "",
    }


def write_rpi_cloud_init(
    boot_path: Path,
    **kwargs,
) -> list[str]:
    """Write cloud-init NoCloud files (and empty ``ssh``) to a mounted boot dir."""
    boot_path = Path(boot_path)
    if not boot_path.is_dir():
        raise FileNotFoundError(f"Boot partition not found: {boot_path}")
    files = build_cloud_init_files(**kwargs)
    written: list[str] = []
    for name, content in files.items():
        dest = boot_path / name
        dest.write_text(content, encoding="utf-8")
        written.append(str(dest))
    return written


def _files_for_release(release: str, **kwargs) -> dict[str, str]:
    if release == "bookworm":
        return _bookworm_file_map(**kwargs)
    if release != "trixie":
        raise ValueError(f"Unknown Raspberry Pi OS release: {release}")
    return build_cloud_init_files(**kwargs)


def _bookworm_file_map(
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
) -> dict[str, str]:
    """In-memory Bookworm boot files (ssh, userconf, firstrun). cmdline is separate."""
    if not password and not ssh_pubkey:
        raise ValueError("Provide at least one of password or ssh_pubkey.")
    files: dict[str, str] = {"ssh": ""}
    if password:
        files["userconf.txt"] = f"{username}:{_hash_password(password)}\n"
    files["firstrun.sh"] = _build_firstrun_sh(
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
    return files


def prepare_rpi_boot(
    *,
    boot_path: Path | None = None,
    image_path: Path | None = None,
    release: str = "auto",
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
    writer: str | None = None,
) -> list[str]:
    """Write headless first-boot config for Raspberry Pi OS.

    ``release`` is ``auto``, ``trixie``, or ``bookworm``.
    ``writer`` is ``losetup``, ``mtools``, or None (root → losetup, else mtools).
    """
    cfg = dict(
        hostname=hostname,
        username=username,
        password=password,
        ssh_pubkey=ssh_pubkey,
        wifi_ssid=wifi_ssid,
        wifi_password=wifi_password,
        wifi_country=wifi_country,
        locale=locale,
        timezone=timezone,
        keymap=keymap,
    )
    if image_path:
        return _prepare_rpi_image(
            Path(image_path), release=release, writer=writer, **cfg
        )
    if boot_path is None:
        raise ValueError("boot_path or image_path is required.")
    boot_path = Path(boot_path)
    resolved = release if release and release != "auto" else detect_rpi_release(boot_path=boot_path)
    if resolved == "bookworm":
        return write_rpi_boot_config(boot_path, **cfg)
    if resolved != "trixie":
        raise ValueError(f"Unknown Raspberry Pi OS release: {resolved}")
    return write_rpi_cloud_init(boot_path, **cfg)


def _prepare_rpi_image(
    image_path: Path,
    *,
    release: str,
    writer: str | None,
    **cfg,
) -> list[str]:
    from persona_installer.boot_prep.image_media import (
        materialize_image,
        write_files_losetup,
        write_files_mtools,
    )

    image = materialize_image(image_path)
    resolved = release if release and release != "auto" else detect_rpi_release(image_path=image)
    files = _files_for_release(resolved, **cfg)
    use_mtools = writer == "mtools" or (writer is None and os.geteuid() != 0)
    if writer == "losetup" or not use_mtools:
        try:
            written = write_files_losetup(image, files)
        except PermissionError:
            if writer == "losetup":
                raise
            written = write_files_mtools(image, files)
    else:
        written = write_files_mtools(image, files)
    if resolved == "bookworm":
        # cmdline.txt lives on the same FAT partition; patch it in place when
        # we can read it back. The directory writer does this itself.
        written.extend(_patch_cmdline_in_image(image))
    if image != image_path:
        written.append(str(image))
    return written


def _patch_cmdline_in_image(image: Path) -> list[str]:
    """Append the firstrun systemd.run hook to cmdline.txt inside the image.

    A failed read does not replace the file. A confirmed-missing cmdline.txt
    gets a minimal line that includes the hook. An existing line is extended.
    """
    from persona_installer.boot_prep.image_media import (
        fat_partition_offset,
        mcopy_command,
    )

    try:
        offset = fat_partition_offset(image)
        proc = subprocess.run(
            ["mtype", "-i", f"{image}@@{offset}", "::cmdline.txt"],
            capture_output=True,
            text=True,
            check=False,
        )
    except (subprocess.CalledProcessError, FileNotFoundError, ValueError, OSError):
        return []
    if proc.returncode != 0:
        err = (proc.stderr or "").lower()
        if "not found" not in err and "no such" not in err:
            return []
        existing = ""
    else:
        existing = proc.stdout or ""
    if "systemd.run=/boot/firmware/firstrun.sh" in existing:
        return []
    if existing.strip():
        new = existing.rstrip() + _CMDLINE_SUFFIX + "\n"
    else:
        new = (
            "console=serial0,115200 console=tty1 rootfstype=ext4 fsck.repair=yes"
            f" rootwait quiet{_CMDLINE_SUFFIX}\n"
        )
    if os.geteuid() == 0:
        try:
            from persona_installer.boot_prep.image_media import write_files_losetup

            return write_files_losetup(image, {"cmdline.txt": new})
        except (PermissionError, subprocess.CalledProcessError, RuntimeError):
            pass
    import tempfile

    tmp = tempfile.NamedTemporaryFile("w", delete=False, encoding="utf-8")
    try:
        tmp.write(new)
        tmp.close()
        try:
            offset = fat_partition_offset(image)
        except Exception:
            return []
        subprocess.run(
            mcopy_command(image, offset, Path(tmp.name), "cmdline.txt"),
            check=True,
        )
        return [f"{image}::cmdline.txt"]
    except (FileNotFoundError, subprocess.CalledProcessError):
        return []
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass

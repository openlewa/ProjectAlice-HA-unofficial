"""Tests for boot media preparation (RPi + Armbian)."""
import os
import stat
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from persona_installer.boot_prep.rpi import (
    _build_firstrun_sh,
    _hash_password,
    _wifi_nmconnection,
    write_rpi_boot_config,
)
from persona_installer.boot_prep.armbian import (
    _build_preset,
    write_armbian_autoconfig,
)


# ── RPi boot prep ─────────────────────────────────────────────────────────


class TestRpiHashPassword:
    def test_hash_returns_string(self):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="$6$abc$hash\n")
            result = _hash_password("secret")
        assert result == "$6$abc$hash"

    def test_hash_raises_on_missing_openssl(self):
        with patch("subprocess.run", side_effect=FileNotFoundError):
            with pytest.raises(RuntimeError, match="openssl"):
                _hash_password("secret")


class TestRpiWifiNmconnection:
    def test_contains_ssid(self):
        content = _wifi_nmconnection("MyNet", "mypassword", "DE")
        assert "ssid=MyNet" in content

    def test_contains_psk(self):
        content = _wifi_nmconnection("MyNet", "mypassword", "DE")
        assert "psk=mypassword" in content

    def test_wpa_key_mgmt(self):
        content = _wifi_nmconnection("MyNet", "mypassword", "DE")
        assert "key-mgmt=wpa-psk" in content

    def test_uuid_present(self):
        content = _wifi_nmconnection("MyNet", "mypassword", "DE")
        assert "uuid=" in content


class TestBuildFirstrunSh:
    def test_contains_hostname(self):
        script = _build_firstrun_sh(
            hostname="mypi", username="pi",
            ssh_pubkey=None, wifi_ssid=None, wifi_password=None,
            wifi_country="DE", locale="de_DE.UTF-8",
            timezone="Europe/Berlin", keymap="de",
        )
        assert "mypi" in script

    def test_enables_ssh(self):
        script = _build_firstrun_sh(
            hostname="mypi", username="pi",
            ssh_pubkey=None, wifi_ssid=None, wifi_password=None,
            wifi_country="DE", locale="de_DE.UTF-8",
            timezone="Europe/Berlin", keymap="de",
        )
        assert "enable_ssh" in script or "systemctl enable ssh" in script

    def test_wifi_block_included(self):
        script = _build_firstrun_sh(
            hostname="mypi", username="pi",
            ssh_pubkey=None,
            wifi_ssid="HomeNet", wifi_password="pass123",
            wifi_country="DE", locale="de_DE.UTF-8",
            timezone="Europe/Berlin", keymap="de",
        )
        assert "HomeNet" in script
        assert "nmconnection" in script

    def test_wifi_block_absent_when_no_ssid(self):
        script = _build_firstrun_sh(
            hostname="mypi", username="pi",
            ssh_pubkey=None, wifi_ssid=None, wifi_password=None,
            wifi_country="DE", locale="de_DE.UTF-8",
            timezone="Europe/Berlin", keymap="de",
        )
        assert "nmconnection" not in script

    def test_pubkey_block_included(self):
        script = _build_firstrun_sh(
            hostname="mypi", username="pi",
            ssh_pubkey="ssh-ed25519 AAAA...",
            wifi_ssid=None, wifi_password=None,
            wifi_country="DE", locale="de_DE.UTF-8",
            timezone="Europe/Berlin", keymap="de",
        )
        assert "authorized_keys" in script
        assert "ssh-ed25519" in script

    def test_self_cleanup_present(self):
        script = _build_firstrun_sh(
            hostname="mypi", username="pi",
            ssh_pubkey=None, wifi_ssid=None, wifi_password=None,
            wifi_country="DE", locale="de_DE.UTF-8",
            timezone="Europe/Berlin", keymap="de",
        )
        assert "rm -f /boot/firmware/firstrun.sh" in script
        assert "sed -i" in script and "cmdline.txt" in script

    def test_locale_in_script(self):
        script = _build_firstrun_sh(
            hostname="mypi", username="pi",
            ssh_pubkey=None, wifi_ssid=None, wifi_password=None,
            wifi_country="DE", locale="de_DE.UTF-8",
            timezone="Europe/Berlin", keymap="de",
        )
        assert "de_DE.UTF-8" in script

    def test_timezone_in_script(self):
        script = _build_firstrun_sh(
            hostname="mypi", username="pi",
            ssh_pubkey=None, wifi_ssid=None, wifi_password=None,
            wifi_country="DE", locale="de_DE.UTF-8",
            timezone="Europe/Berlin", keymap="de",
        )
        assert "Europe/Berlin" in script


class TestWriteRpiBootConfig:
    def test_raises_if_no_boot_path(self):
        with pytest.raises(FileNotFoundError):
            write_rpi_boot_config(
                Path("/nonexistent/boot"), hostname="pi",
                username="pi", password="secret",
            )

    def test_raises_if_no_auth(self, tmp_path: Path):
        with pytest.raises(ValueError, match="password"):
            write_rpi_boot_config(
                tmp_path, hostname="pi", username="pi",
            )

    def test_writes_ssh_file(self, tmp_path: Path):
        with patch(
            "persona_installer.boot_prep.rpi._hash_password",
            return_value="$6$fakehash",
        ):
            write_rpi_boot_config(tmp_path, hostname="pi", username="pi", password="x")
        assert (tmp_path / "ssh").exists()

    def test_writes_userconf(self, tmp_path: Path):
        with patch(
            "persona_installer.boot_prep.rpi._hash_password",
            return_value="$6$fakehash",
        ):
            write_rpi_boot_config(tmp_path, hostname="pi", username="pi", password="x")
        userconf = tmp_path / "userconf.txt"
        assert userconf.exists()
        assert "pi:$6$fakehash" in userconf.read_text()

    def test_writes_firstrun_sh(self, tmp_path: Path):
        with patch(
            "persona_installer.boot_prep.rpi._hash_password",
            return_value="$6$fakehash",
        ):
            write_rpi_boot_config(tmp_path, hostname="myhost", username="pi", password="x")
        firstrun = tmp_path / "firstrun.sh"
        assert firstrun.exists()
        assert firstrun.stat().st_mode & stat.S_IXUSR  # executable
        assert "myhost" in firstrun.read_text()

    def test_modifies_cmdline(self, tmp_path: Path):
        (tmp_path / "cmdline.txt").write_text(
            "console=tty1 root=PARTUUID=abc rootfstype=ext4 rootwait quiet\n"
        )
        with patch(
            "persona_installer.boot_prep.rpi._hash_password",
            return_value="$6$fakehash",
        ):
            write_rpi_boot_config(tmp_path, hostname="pi", username="pi", password="x")
        content = (tmp_path / "cmdline.txt").read_text()
        assert "systemd.run=/boot/firmware/firstrun.sh" in content

    def test_no_duplicate_cmdline_hook(self, tmp_path: Path):
        existing = "console=tty1 rootwait systemd.run=/boot/firmware/firstrun.sh\n"
        (tmp_path / "cmdline.txt").write_text(existing)
        with patch(
            "persona_installer.boot_prep.rpi._hash_password",
            return_value="$6$fakehash",
        ):
            write_rpi_boot_config(tmp_path, hostname="pi", username="pi", password="x")
        content = (tmp_path / "cmdline.txt").read_text()
        assert content.count("systemd.run=") == 1

    def test_returns_list_of_written_files(self, tmp_path: Path):
        with patch(
            "persona_installer.boot_prep.rpi._hash_password",
            return_value="$6$fakehash",
        ):
            written = write_rpi_boot_config(tmp_path, hostname="pi", username="pi", password="x")
        assert len(written) >= 2
        for f in written:
            assert Path(f).exists()

    def test_pubkey_only_no_userconf(self, tmp_path: Path):
        written = write_rpi_boot_config(
            tmp_path, hostname="pi", username="pi",
            ssh_pubkey="ssh-ed25519 AAAA...",
        )
        assert not (tmp_path / "userconf.txt").exists()
        assert (tmp_path / "firstrun.sh").exists()
        assert "ssh-ed25519" in (tmp_path / "firstrun.sh").read_text()


# ── Armbian autoconfig ────────────────────────────────────────────────────


class TestBuildArmbianPreset:
    def test_contains_hostname(self):
        content = _build_preset(
            hostname="myq6a", root_password="pass",
            username="ubuntu", user_password="pass",
            user_realname="User",
            wifi_ssid=None, wifi_password=None, wifi_country="DE",
            locale="de_DE.UTF-8", timezone="Europe/Berlin",
        )
        assert 'PRESET_HOSTNAME="myq6a"' in content

    def test_contains_root_password(self):
        content = _build_preset(
            hostname="myq6a", root_password="rootpass",
            username="ubuntu", user_password="userpass",
            user_realname="User",
            wifi_ssid=None, wifi_password=None, wifi_country="DE",
            locale="de_DE.UTF-8", timezone="Europe/Berlin",
        )
        assert 'PRESET_ROOT_PASSWORD="rootpass"' in content

    def test_contains_user_name(self):
        content = _build_preset(
            hostname="myq6a", root_password="pass",
            username="ubuntu", user_password="pass",
            user_realname="User",
            wifi_ssid=None, wifi_password=None, wifi_country="DE",
            locale="de_DE.UTF-8", timezone="Europe/Berlin",
        )
        assert 'PRESET_USER_NAME="ubuntu"' in content

    def test_wifi_block_included(self):
        content = _build_preset(
            hostname="myq6a", root_password="pass",
            username="ubuntu", user_password="pass",
            user_realname="User",
            wifi_ssid="HomeNet", wifi_password="wifipass", wifi_country="DE",
            locale="de_DE.UTF-8", timezone="Europe/Berlin",
        )
        assert 'PRESET_NET_WIFI_SSID="HomeNet"' in content
        assert 'PRESET_NET_WIFI_KEY="wifipass"' in content
        assert 'PRESET_NET_WIFI_COUNTRYCODE="DE"' in content

    def test_ethernet_when_no_wifi(self):
        content = _build_preset(
            hostname="myq6a", root_password="pass",
            username="ubuntu", user_password="pass",
            user_realname="User",
            wifi_ssid=None, wifi_password=None, wifi_country="DE",
            locale="de_DE.UTF-8", timezone="Europe/Berlin",
        )
        assert "PRESET_NET_ETHERNET_ENABLED" in content
        assert "PRESET_NET_WIFI_ENABLED" not in content

    def test_locale_and_timezone(self):
        content = _build_preset(
            hostname="q", root_password="p",
            username="u", user_password="p",
            user_realname="U",
            wifi_ssid=None, wifi_password=None, wifi_country="DE",
            locale="de_DE.UTF-8", timezone="Europe/Berlin",
        )
        assert 'PRESET_LOCALE="de_DE.UTF-8"' in content
        assert 'PRESET_TIMEZONE="Europe/Berlin"' in content


class TestWriteArmbianAutoconfig:
    def test_raises_if_no_rootfs_path(self):
        with pytest.raises(FileNotFoundError):
            write_armbian_autoconfig(
                Path("/nonexistent"), root_password="p",
            )

    def test_raises_if_no_passwords(self, tmp_path: Path):
        with pytest.raises(ValueError, match="password"):
            write_armbian_autoconfig(tmp_path)

    def test_writes_preset_file(self, tmp_path: Path):
        # Armbian expects /root/.not_logged_in_yet inside rootfs
        written = write_armbian_autoconfig(
            tmp_path,
            hostname="myq6a",
            root_password="rootpass",
            username="ubuntu",
            user_password="userpass",
        )
        preset = tmp_path / "root" / ".not_logged_in_yet"
        assert preset.exists()
        content = preset.read_text()
        assert "myq6a" in content
        assert "rootpass" in content

    def test_writes_ssh_authorized_keys(self, tmp_path: Path):
        (tmp_path / "home" / "ubuntu").mkdir(parents=True)
        (tmp_path / "root").mkdir(parents=True, exist_ok=True)
        written = write_armbian_autoconfig(
            tmp_path,
            root_password="pass",
            username="ubuntu",
            user_password="pass",
            ssh_pubkey="ssh-ed25519 AAAA...",
        )
        root_ak = tmp_path / "root" / ".ssh" / "authorized_keys"
        assert root_ak.exists()
        assert "ssh-ed25519" in root_ak.read_text()

    def test_returns_list_of_written_files(self, tmp_path: Path):
        written = write_armbian_autoconfig(
            tmp_path,
            root_password="pass",
            username="ubuntu",
            user_password="pass",
        )
        assert len(written) >= 1
        for f in written:
            assert Path(f).exists()


# ── CLI prepare-boot command ──────────────────────────────────────────────


class TestPrepareBootCommand:
    def test_help_output(self):
        from click.testing import CliRunner
        from persona_installer.cli import main
        runner = CliRunner()
        result = runner.invoke(main, ["prepare-boot", "--help"])
        assert result.exit_code == 0
        assert "prepare" in result.output.lower() or "boot" in result.output.lower()

    def test_non_interactive_requires_board(self):
        from click.testing import CliRunner
        from persona_installer.cli import main
        runner = CliRunner()
        result = runner.invoke(main, ["prepare-boot", "--non-interactive"])
        assert result.exit_code != 0

    def test_install_sh_contains_boot_prep(self):
        install_sh = Path(__file__).parent.parent / "install.sh"
        content = install_sh.read_text()
        assert "_run_boot_prep" in content
        assert "_wait_for_ssh" in content
        assert "prepare-boot" in content

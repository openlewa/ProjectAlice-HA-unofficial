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
        assert "--rpi-release" in content
        assert "mtools" in content


# ── Trixie cloud-init + image writing ─────────────────────────────────────


class TestCloudInitFiles:
    def test_user_data_header_and_ssh(self):
        from persona_installer.boot_prep.rpi import build_cloud_init_files

        with patch("persona_installer.boot_prep.rpi._hash_password", return_value="$6$abc$hash"):
            files = build_cloud_init_files(
                hostname="persona-shell",
                username="pi",
                password="secret",
                ssh_pubkey="ssh-ed25519 AAAAC3 testhost",
                wifi_ssid="Heimnetz",
                wifi_password="wlan",
                wifi_country="DE",
                locale="de_DE.UTF-8",
                timezone="Europe/Berlin",
            )
        assert files["user-data"].startswith("#cloud-config\n")
        assert 'hostname: "persona-shell"' in files["user-data"]
        assert 'name: "pi"' in files["user-data"]
        assert 'passwd: "$6$abc$hash"' in files["user-data"]
        assert "enable_ssh: true" in files["user-data"]
        assert "ssh-ed25519 AAAAC3 testhost" in files["user-data"]
        assert "locale: \"de_DE.UTF-8\"" in files["user-data"]
        assert files["ssh"] == ""
        net = files["network-config"]
        assert "version: 2" in net
        assert "renderer: NetworkManager" in net
        assert 'regulatory-domain: "DE"' in net
        assert '"Heimnetz"' in net
        assert 'password: "wlan"' in net
        assert "eth0:" in net
        assert "instance-id:" in files["meta-data"]
        assert 'local-hostname: "persona-shell"' in files["meta-data"]

    def test_pubkey_only_locks_password(self):
        from persona_installer.boot_prep.rpi import build_user_data

        text = build_user_data(ssh_pubkey="ssh-ed25519 AAAAC3 key")
        assert "lock_passwd: true" in text
        assert "\n    passwd:" not in text

    def test_requires_secret(self):
        from persona_installer.boot_prep.rpi import build_cloud_init_files

        with pytest.raises(ValueError):
            build_cloud_init_files()


class TestReleaseDetect:
    def test_user_data_selects_trixie_even_if_issue_says_bookworm(self):
        from persona_installer.boot_prep.rpi import detect_release_from_boot_names

        assert detect_release_from_boot_names(
            ["user-data", "network-config", "meta-data", "issue.txt"],
            "Raspberry Pi reference Debian GNU/Linux 12 (bookworm)",
        ) == "trixie"

    def test_bookworm_issue_without_cloud_init(self):
        from persona_installer.boot_prep.rpi import detect_release_from_boot_names

        assert detect_release_from_boot_names(
            ["cmdline.txt", "config.txt", "issue.txt"],
            "Debian GNU/Linux 12 (bookworm)",
        ) == "bookworm"

    def test_early_trixie_without_user_data_uses_firstrun(self):
        from persona_installer.boot_prep.rpi import detect_release_from_boot_names

        # 2025-10-01 Trixie still used init_format systemd.
        assert detect_release_from_boot_names(
            ["cmdline.txt", "issue.txt"],
            "",
            'VERSION_CODENAME=trixie\nPRETTY_NAME="Debian GNU/Linux 13 (trixie)"\n',
        ) == "bookworm"

    def test_unreadable_defaults_to_trixie(self):
        from persona_installer.boot_prep.rpi import detect_release_from_boot_names

        assert detect_release_from_boot_names([]) == "trixie"

    def test_prepare_auto_on_empty_dir_writes_cloud_init(self, tmp_path: Path):
        from persona_installer.boot_prep.rpi import prepare_rpi_boot

        with patch("persona_installer.boot_prep.rpi._hash_password", return_value="$6$hash"):
            prepare_rpi_boot(boot_path=tmp_path, release="auto", password="secret")
        text = (tmp_path / "user-data").read_text()
        assert text.startswith("#cloud-config\n")
        assert (tmp_path / "ssh").read_text() == ""
        assert (tmp_path / "network-config").exists()
        assert (tmp_path / "meta-data").exists()
        assert not (tmp_path / "firstrun.sh").exists()

    def test_prepare_bookworm_flag_keeps_firstrun(self, tmp_path: Path):
        from persona_installer.boot_prep.rpi import prepare_rpi_boot

        with patch("persona_installer.boot_prep.rpi._hash_password", return_value="$6$hash"):
            prepare_rpi_boot(boot_path=tmp_path, release="bookworm", password="secret")
        assert (tmp_path / "firstrun.sh").exists()
        assert (tmp_path / "ssh").exists()
        assert (tmp_path / "userconf.txt").exists()
        assert not (tmp_path / "user-data").exists()

    def test_prepare_auto_detects_existing_user_data(self, tmp_path: Path):
        from persona_installer.boot_prep.rpi import prepare_rpi_boot

        (tmp_path / "user-data").write_text("#cloud-config\nhostname: stock\n")
        (tmp_path / "issue.txt").write_text("Debian GNU/Linux 13 (trixie)\n")
        with patch("persona_installer.boot_prep.rpi._hash_password", return_value="$6$hash"):
            prepare_rpi_boot(boot_path=tmp_path, password="secret", hostname="persona-shell")
        assert 'hostname: "persona-shell"' in (tmp_path / "user-data").read_text()
        assert (tmp_path / "ssh").exists()


class TestImageOffsetAndMtools:
    def test_parse_sfdisk_offset(self):
        from persona_installer.boot_prep.image_media import parse_sfdisk_offset

        dump = """\
label: dos
unit: sectors
sector-size: 512

raspios.img1 : start=        8192, size=   1048576, type=c, bootable
raspios.img2 : start=     1056768, size=  12345678, type=83
"""
        assert parse_sfdisk_offset(dump) == 8192 * 512
        assert parse_sfdisk_offset(dump, which=1) == 1056768 * 512

    def test_parse_sfdisk_rejects_empty(self):
        from persona_installer.boot_prep.image_media import parse_sfdisk_offset

        with pytest.raises(ValueError):
            parse_sfdisk_offset("label: dos\n")

    def test_parse_mdir_names(self):
        from persona_installer.boot_prep.image_media import parse_mdir_names

        text = "Volume in drive : has no label\n::/user-data\n::/network-config\n::/issue.txt\n"
        names = parse_mdir_names(text)
        assert names == ["user-data", "network-config", "issue.txt"]

    def test_mcopy_command_uses_byte_offset(self, tmp_path: Path):
        from persona_installer.boot_prep.image_media import mcopy_command, write_files_mtools

        image = tmp_path / "raspios.img"
        image.write_bytes(b"not-a-real-image")
        calls: list[list[str]] = []

        def runner(cmd, check=False, **kwargs):
            calls.append(list(cmd))
            return MagicMock(returncode=0, stdout="", stderr="")

        written = write_files_mtools(
            image,
            {"ssh": "", "user-data": "#cloud-config\n"},
            offset=4194304,
            runner=runner,
        )
        assert calls[0][0] == "mcopy"
        assert "-o" in calls[0]
        assert f"{image}@@4194304" in calls[0]
        assert calls[0][-1] == "::ssh"
        assert calls[1][-1] == "::user-data"
        assert any(name.endswith("::ssh") for name in written)
        argv = mcopy_command(image, 4194304, tmp_path / "local", "meta-data")
        assert argv[-1] == "::meta-data"

    def test_mtools_missing_raises(self, tmp_path: Path):
        from persona_installer.boot_prep.image_media import write_files_mtools

        image = tmp_path / "raspios.img"
        image.write_bytes(b"x")

        def runner(cmd, check=False, **kwargs):
            raise FileNotFoundError(cmd[0])

        with pytest.raises(RuntimeError, match="mtools"):
            write_files_mtools(image, {"ssh": ""}, offset=512, runner=runner)

    def test_decompress_img_xz(self, tmp_path: Path):
        import lzma

        from persona_installer.boot_prep.image_media import materialize_image

        payload = b"raw-image-bytes"
        xz_path = tmp_path / "raspios.img.xz"
        xz_path.write_bytes(lzma.compress(payload))
        img = materialize_image(xz_path)
        assert img.name == "raspios.img"
        assert img.read_bytes() == payload
        # second call keeps the existing .img
        assert materialize_image(xz_path) == img

    def test_losetup_argv_includes_partscan(self, tmp_path: Path):
        from persona_installer.boot_prep.image_media import write_files_losetup

        image = tmp_path / "raspios.img"
        image.write_bytes(b"x")
        mount = tmp_path / "mnt"
        mount.mkdir()
        calls: list[list[str]] = []

        def runner(cmd, check=False, **kwargs):
            calls.append(list(cmd))
            if cmd[0] == "losetup" and "--find" in cmd:
                return MagicMock(returncode=0, stdout="/dev/loop7\n")
            return MagicMock(returncode=0, stdout="")

        with patch("os.geteuid", return_value=0), patch("tempfile.mkdtemp", return_value=str(mount)):
            write_files_losetup(image, {"ssh": "", "user-data": "#cloud-config\n"}, runner=runner)
        assert calls[0] == ["losetup", "--find", "--show", "-P", str(image)]
        assert (mount / "ssh").read_text() == ""
        assert (mount / "user-data").read_text().startswith("#cloud-config")
        assert ["umount", str(mount)] in calls
        assert ["losetup", "-d", "/dev/loop7"] in calls

    def test_prepare_image_delegates_to_mtools(self, tmp_path: Path):
        from persona_installer.boot_prep.rpi import prepare_rpi_boot

        image = tmp_path / "raspios.img"
        image.write_bytes(b"x")
        with patch("os.geteuid", return_value=1000), patch(
            "persona_installer.boot_prep.rpi._hash_password", return_value="$6$hash"
        ), patch(
            "persona_installer.boot_prep.image_media.write_files_mtools",
            return_value=[f"{image}::ssh"],
        ) as mcopy:
            prepare_rpi_boot(image_path=image, release="trixie", password="secret", hostname="pi5")
        files = mcopy.call_args.args[1]
        assert files["user-data"].startswith("#cloud-config\n")
        assert "enable_ssh: true" in files["user-data"]
        assert files["ssh"] == ""
        assert 'hostname: "pi5"' in files["meta-data"]

    def test_cli_accepts_rpi_image_without_boot_path(self, tmp_path: Path):
        from click.testing import CliRunner
        from persona_installer.cli import main

        image = tmp_path / "raspios.img"
        image.write_bytes(b"x")
        with patch("os.geteuid", return_value=1000), patch(
            "persona_installer.boot_prep.rpi._hash_password", return_value="$6$hash"
        ), patch(
            "persona_installer.boot_prep.image_media.write_files_mtools",
            return_value=["ok"],
        ):
            result = CliRunner().invoke(
                main,
                [
                    "prepare-boot",
                    "--non-interactive",
                    "--board",
                    "rpi_hailo",
                    "--image",
                    str(image),
                    "--password",
                    "secret",
                    "--rpi-release",
                    "trixie",
                ],
            )
        assert result.exit_code == 0, result.output

"""Tests for AnsibleRunner – inventory generation and command building."""
import textwrap
from pathlib import Path

import pytest

from persona_installer.ansible_runner import AnsibleRunner
from persona_installer.state import Session


@pytest.fixture()
def session_rpi():
    return Session(
        host="192.168.1.50",
        port=22,
        user="pi",
        password="raspberry",
        connected=True,
        target_os="rpi_os",
        ha_config_dir="/home/pi/homeassistant",
        ha_version="stable",
        initial_persona="redqueen",
        install_containment_skill=True,
    )


@pytest.fixture()
def session_armbian():
    return Session(
        host="10.0.0.5",
        port=2222,
        user="ubuntu",
        key_path="/home/user/.ssh/id_ed25519",
        connected=True,
        target_os="armbian",
        ha_config_dir="/home/ubuntu/homeassistant",
        ha_version="beta",
        initial_persona="takoma",
        install_containment_skill=False,
    )


class TestInventoryGeneration:
    def test_rpi_host_line(self, session_rpi: Session):
        runner = AnsibleRunner(session_rpi)
        inv = runner.build_inventory()
        assert "192.168.1.50 ansible_port=22 ansible_user=pi" in inv

    def test_rpi_target_os_var(self, session_rpi: Session):
        runner = AnsibleRunner(session_rpi)
        inv = runner.build_inventory()
        assert "target_os=rpi_os" in inv

    def test_rpi_ha_config_dir(self, session_rpi: Session):
        runner = AnsibleRunner(session_rpi)
        inv = runner.build_inventory()
        assert "ha_config_dir=/home/pi/homeassistant" in inv

    def test_rpi_password_in_inv(self, session_rpi: Session):
        runner = AnsibleRunner(session_rpi)
        inv = runner.build_inventory()
        assert "ansible_ssh_pass=raspberry" in inv

    def test_armbian_host_line(self, session_armbian: Session):
        runner = AnsibleRunner(session_armbian)
        inv = runner.build_inventory()
        assert "10.0.0.5 ansible_port=2222 ansible_user=ubuntu" in inv

    def test_armbian_target_os_var(self, session_armbian: Session):
        runner = AnsibleRunner(session_armbian)
        inv = runner.build_inventory()
        assert "target_os=armbian" in inv

    def test_armbian_key_path_in_inv(self, session_armbian: Session):
        runner = AnsibleRunner(session_armbian)
        inv = runner.build_inventory()
        assert "ansible_ssh_private_key_file=/home/user/.ssh/id_ed25519" in inv

    def test_containment_skill_false(self, session_armbian: Session):
        runner = AnsibleRunner(session_armbian)
        inv = runner.build_inventory()
        assert "install_containment_skill=false" in inv

    def test_containment_skill_true(self, session_rpi: Session):
        runner = AnsibleRunner(session_rpi)
        inv = runner.build_inventory()
        assert "install_containment_skill=true" in inv

    def test_initial_persona(self, session_armbian: Session):
        runner = AnsibleRunner(session_armbian)
        inv = runner.build_inventory()
        assert "initial_persona=takoma" in inv

    def test_inventory_group_header(self, session_rpi: Session):
        runner = AnsibleRunner(session_rpi)
        inv = runner.build_inventory()
        assert "[persona_shell_target]" in inv
        assert "[persona_shell_target:vars]" in inv

    def test_write_inventory_creates_file(self, session_rpi: Session, tmp_path: Path):
        runner = AnsibleRunner(session_rpi, ansible_dir=tmp_path)
        inv_path = runner._write_inventory()
        try:
            assert inv_path.exists()
            content = inv_path.read_text()
            assert "192.168.1.50" in content
        finally:
            inv_path.unlink(missing_ok=True)

    def test_write_inventory_cleaned_up(self, session_rpi: Session, tmp_path: Path):
        """After _write_inventory the caller owns cleanup; test it's a real temp file."""
        runner = AnsibleRunner(session_rpi, ansible_dir=tmp_path)
        path = runner._write_inventory()
        assert path.suffix == ".ini"
        assert path.name.startswith("persona_installer_inv_")
        path.unlink(missing_ok=True)


class TestExtraVarsArgs:
    def test_extra_vars_contains_os(self, session_rpi: Session):
        runner = AnsibleRunner(session_rpi)
        args = runner._extra_vars_args()
        joined = " ".join(args)
        assert "target_os=rpi_os" in joined

    def test_extra_vars_contains_persona(self, session_armbian: Session):
        runner = AnsibleRunner(session_armbian)
        args = runner._extra_vars_args()
        joined = " ".join(args)
        assert "initial_persona=takoma" in joined

    def test_extra_vars_flag(self, session_rpi: Session):
        runner = AnsibleRunner(session_rpi)
        args = runner._extra_vars_args()
        assert args[0] == "-e"

    def test_no_target_os_defaults_to_rpi(self):
        s = Session(host="1.2.3.4", connected=True)
        runner = AnsibleRunner(s)
        args = runner._extra_vars_args()
        assert "target_os=rpi_os" in " ".join(args)

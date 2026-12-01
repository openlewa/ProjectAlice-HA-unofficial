"""Tests for AnsibleRunner – inventory generation and command building."""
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
        board="rpi_hailo",
        stack_dir="/home/pi/persona-voice-stack",
        ollama_model="qwen2.5:1.5b",
        whisper_model="tiny-int8",
        piper_voice="de_DE-thorsten-low",
        install_ollama=True,
        install_whisper=True,
        install_piper=True,
        install_openwakeword=True,
    )


@pytest.fixture()
def session_q6a():
    return Session(
        host="10.0.0.5",
        port=2222,
        user="ubuntu",
        key_path="/home/user/.ssh/id_ed25519",
        connected=True,
        board="q6a_armbian",
        stack_dir="/home/ubuntu/persona-voice-stack",
        ollama_model="qwen2.5:3b",
        whisper_model="base-int8",
        piper_voice="de_DE-eva_k-x_low",
        install_ollama=True,
        install_whisper=True,
        install_piper=False,
        install_openwakeword=False,
    )


class TestInventoryGeneration:
    def test_rpi_host_line(self, session_rpi: Session):
        inv = AnsibleRunner(session_rpi).build_inventory()
        assert "192.168.1.50 ansible_port=22 ansible_user=pi" in inv

    def test_rpi_board_var(self, session_rpi: Session):
        inv = AnsibleRunner(session_rpi).build_inventory()
        assert "board=rpi_hailo" in inv

    def test_rpi_stack_dir(self, session_rpi: Session):
        inv = AnsibleRunner(session_rpi).build_inventory()
        assert "stack_dir=/home/pi/persona-voice-stack" in inv

    def test_rpi_ollama_model(self, session_rpi: Session):
        inv = AnsibleRunner(session_rpi).build_inventory()
        assert "ollama_model=qwen2.5:1.5b" in inv

    def test_rpi_whisper_model(self, session_rpi: Session):
        inv = AnsibleRunner(session_rpi).build_inventory()
        assert "whisper_model=tiny-int8" in inv

    def test_rpi_piper_voice(self, session_rpi: Session):
        inv = AnsibleRunner(session_rpi).build_inventory()
        assert "piper_voice=de_DE-thorsten-low" in inv

    def test_rpi_password_in_inv(self, session_rpi: Session):
        inv = AnsibleRunner(session_rpi).build_inventory()
        assert "ansible_ssh_pass=raspberry" in inv

    def test_q6a_host_line(self, session_q6a: Session):
        inv = AnsibleRunner(session_q6a).build_inventory()
        assert "10.0.0.5 ansible_port=2222 ansible_user=ubuntu" in inv

    def test_q6a_board_var(self, session_q6a: Session):
        inv = AnsibleRunner(session_q6a).build_inventory()
        assert "board=q6a_armbian" in inv

    def test_q6a_key_path(self, session_q6a: Session):
        inv = AnsibleRunner(session_q6a).build_inventory()
        assert "ansible_ssh_private_key_file=/home/user/.ssh/id_ed25519" in inv

    def test_service_flags_false(self, session_q6a: Session):
        inv = AnsibleRunner(session_q6a).build_inventory()
        assert "install_piper=false" in inv
        assert "install_openwakeword=false" in inv

    def test_service_flags_true(self, session_rpi: Session):
        inv = AnsibleRunner(session_rpi).build_inventory()
        assert "install_ollama=true" in inv
        assert "install_whisper=true" in inv

    def test_inventory_group_headers(self, session_rpi: Session):
        inv = AnsibleRunner(session_rpi).build_inventory()
        assert "[persona_shell_target]" in inv
        assert "[persona_shell_target:vars]" in inv

    def test_write_inventory_file(self, session_rpi: Session, tmp_path: Path):
        runner = AnsibleRunner(session_rpi, ansible_dir=tmp_path)
        path = runner._write_inventory()
        try:
            assert path.exists()
            assert "192.168.1.50" in path.read_text()
        finally:
            path.unlink(missing_ok=True)

    def test_write_inventory_tmp_prefix(self, session_rpi: Session, tmp_path: Path):
        runner = AnsibleRunner(session_rpi, ansible_dir=tmp_path)
        path = runner._write_inventory()
        assert path.name.startswith("persona_installer_inv_")
        path.unlink(missing_ok=True)

    def test_no_board_defaults_to_rpi_hailo(self):
        s = Session(host="1.2.3.4", connected=True)
        inv = AnsibleRunner(s).build_inventory()
        assert "board=rpi_hailo" in inv


class TestLocalMode:
    def test_localhost_inventory_uses_shipped_file(self, session_rpi: Session, tmp_path: Path):
        # Create a fake inventory_localhost.ini so the runner can find it
        fake_inv = tmp_path / "inventory_localhost.ini"
        fake_inv.write_text("[persona_shell_target]\nlocalhost ansible_connection=local\n")
        runner = AnsibleRunner(session_rpi, ansible_dir=tmp_path)
        path = runner._localhost_inventory()
        assert path.exists()
        assert "localhost" in path.read_text()

    def test_localhost_inventory_fallback(self, session_rpi: Session, tmp_path: Path):
        # No shipped file → creates a temp one
        runner = AnsibleRunner(session_rpi, ansible_dir=tmp_path)
        path = runner._localhost_inventory()
        try:
            content = path.read_text()
            assert "localhost" in content
            assert "ansible_connection=local" in content
        finally:
            path.unlink(missing_ok=True)


class TestEvarsArgs:
    def test_evars_contains_board(self, session_rpi: Session):
        args = AnsibleRunner(session_rpi)._evars_args()
        assert "board=rpi_hailo" in " ".join(args)

    def test_evars_contains_model(self, session_q6a: Session):
        args = AnsibleRunner(session_q6a)._evars_args()
        assert "ollama_model=qwen2.5:3b" in " ".join(args)

    def test_evars_flag(self, session_rpi: Session):
        args = AnsibleRunner(session_rpi)._evars_args()
        assert args[0] == "-e"

    def test_evars_no_board_defaults(self):
        s = Session(host="1.2.3.4", connected=True)
        args = AnsibleRunner(s)._evars_args()
        assert "board=rpi_hailo" in " ".join(args)

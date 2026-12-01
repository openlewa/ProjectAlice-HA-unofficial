"""Tests for image_build menu helpers."""
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from persona_installer.menus.image_build import _run_image_build, _IMAGE_BUILD_DIR
from persona_installer.state import Session


def test_image_build_dir_exists():
    """The image_build directory must ship with the package."""
    assert _IMAGE_BUILD_DIR.is_dir(), \
        f"Expected image_build dir at {_IMAGE_BUILD_DIR}"


def test_rpi_build_script_exists():
    script = _IMAGE_BUILD_DIR / "rpi" / "build-image.sh"
    assert script.exists(), f"Missing: {script}"
    assert script.stat().st_mode & 0o111, "build-image.sh must be executable"


def test_q6a_build_script_exists():
    script = _IMAGE_BUILD_DIR / "q6a" / "build-image.sh"
    assert script.exists(), f"Missing: {script}"
    assert script.stat().st_mode & 0o111, "build-image.sh must be executable"


def test_sdm_plugin_exists():
    plugin = _IMAGE_BUILD_DIR / "rpi" / "sdm-plugin-persona-shell.sh"
    assert plugin.exists(), f"Missing: {plugin}"


def test_q6a_customize_script_exists():
    script = _IMAGE_BUILD_DIR / "q6a" / "customize-image.sh"
    assert script.exists(), f"Missing: {script}"


def test_run_image_build_missing_script(tmp_path: Path):
    """If the board build script does not exist, _run_image_build prints error."""
    with patch("persona_installer.menus.image_build._IMAGE_BUILD_DIR", tmp_path), \
         patch("click.pause"), \
         patch("persona_installer.menus.image_build.print_error") as mock_error:
        _run_image_build(
            board="rpi_hailo",
            image_path="/tmp/fake.img",
            output_path="/tmp/out.img",
            ollama_model="qwen2.5:1.5b",
            whisper_model="tiny-int8",
            piper_voice="de_DE-thorsten-low",
        )
        mock_error.assert_called_once()


def test_run_image_build_calls_subprocess(tmp_path: Path):
    """When the script exists, subprocess.run is called with sudo + correct args."""
    # Create a fake build script
    fake_rpi_dir = tmp_path / "rpi"
    fake_rpi_dir.mkdir()
    fake_script = fake_rpi_dir / "build-image.sh"
    fake_script.touch()
    fake_script.chmod(0o755)

    with patch("persona_installer.menus.image_build._IMAGE_BUILD_DIR", tmp_path), \
         patch("subprocess.run", return_value=MagicMock(returncode=0)) as mock_run, \
         patch("click.pause"), \
         patch("click.echo"), \
         patch("persona_installer.menus.image_build.print_success"), \
         patch("persona_installer.menus.image_build._print_flash_instructions"):
        _run_image_build(
            board="rpi_hailo",
            image_path="/tmp/base.img",
            output_path="/tmp/out.img",
            ollama_model="qwen2.5:1.5b",
            whisper_model="tiny-int8",
            piper_voice="de_DE-thorsten-low",
            wifi_ssid="HomeNet",
            wifi_password="secret",
        )
        assert mock_run.called
        cmd = mock_run.call_args[0][0]
        assert cmd[0] == "sudo"
        assert "--image=/tmp/base.img" in cmd
        assert "--ollama-model=qwen2.5:1.5b" in cmd
        assert "--wifi-ssid=HomeNet" in cmd


def test_install_sh_has_correct_modes():
    """install.sh must contain both mode keywords."""
    install_sh = Path(__file__).parent.parent / "install.sh"
    assert install_sh.exists(), f"Missing: {install_sh}"
    content = install_sh.read_text()
    assert "control" in content
    assert "local" in content
    assert "--non-interactive" in content
    assert "--build-image" in content
    assert "_detect_board" in content

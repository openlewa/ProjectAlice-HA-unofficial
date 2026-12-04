"""Tests for utility helpers."""
import socket
from unittest.mock import MagicMock, patch

from persona_installer.utils import (
    BOARD_CHOICES,
    BOARD_DEFAULT_STACK_DIR,
    BOARD_DEFAULT_USER,
    OLLAMA_MODELS,
    PIPER_VOICES,
    WHISPER_MODELS,
    probe_tcp,
)


def test_board_choices_has_required_boards():
    assert "rpi_hailo" in BOARD_CHOICES
    assert "q6a_armbian" in BOARD_CHOICES


def test_board_default_user_pi_for_rpi():
    assert BOARD_DEFAULT_USER["rpi_hailo"] == "pi"


def test_board_default_user_ubuntu_for_q6a():
    assert BOARD_DEFAULT_USER["q6a_armbian"] == "ubuntu"


def test_board_default_stack_dirs():
    assert BOARD_DEFAULT_STACK_DIR["rpi_hailo"] == "/opt/persona-shell"
    assert BOARD_DEFAULT_STACK_DIR["q6a_armbian"] == "/opt/persona-shell"


def test_ollama_models_has_qwen_variants():
    assert "qwen2.5:3b" in OLLAMA_MODELS
    assert "qwen2.5:1.5b" in OLLAMA_MODELS


def test_whisper_models_has_tiny():
    assert "tiny-int8" in WHISPER_MODELS


def test_piper_voices_has_german():
    german_voices = [k for k in PIPER_VOICES if k.startswith("de_DE")]
    assert len(german_voices) >= 1


def test_probe_tcp_success():
    mock_conn = MagicMock()
    mock_conn.__enter__ = MagicMock(return_value=mock_conn)
    mock_conn.__exit__ = MagicMock(return_value=False)
    with patch("socket.create_connection", return_value=mock_conn):
        assert probe_tcp("192.168.1.1", 22) is True


def test_probe_tcp_timeout():
    with patch("socket.create_connection", side_effect=socket.timeout):
        assert probe_tcp("192.168.1.1", 22, timeout=0.001) is False


def test_probe_tcp_os_error():
    with patch("socket.create_connection", side_effect=OSError("refused")):
        assert probe_tcp("192.168.1.1", 22) is False

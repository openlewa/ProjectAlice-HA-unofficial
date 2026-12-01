"""Tests for utility helpers."""
from unittest.mock import patch, MagicMock
import socket

from persona_installer.utils import (
    OS_CHOICES,
    PERSONA_CHOICES,
    HA_VERSION_CHOICES,
    probe_tcp,
)


def test_os_choices_has_required_keys():
    assert "rpi_os" in OS_CHOICES
    assert "armbian" in OS_CHOICES


def test_persona_choices_has_redqueen():
    assert "redqueen" in PERSONA_CHOICES


def test_ha_version_choices_has_stable():
    assert "stable" in HA_VERSION_CHOICES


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

"""Tests for Session state dataclass."""
from persona_installer.state import Session


def test_session_defaults():
    s = Session()
    assert s.host is None
    assert s.port == 22
    assert s.user == "pi"
    assert not s.connected
    assert s.target_os is None
    assert s.ha_version == "stable"
    assert s.initial_persona == "redqueen"
    assert s.install_containment_skill is True


def test_connection_label_not_connected():
    s = Session()
    label = s.connection_label()
    assert "nicht verbunden" in label
    assert "not connected" in label


def test_connection_label_connected():
    s = Session(host="192.168.1.100", port=22, user="pi", connected=True)
    label = s.connection_label()
    assert "pi@192.168.1.100:22" == label


def test_session_os_field():
    s = Session(target_os="armbian")
    assert s.target_os == "armbian"

    s.target_os = "rpi_os"
    assert s.target_os == "rpi_os"

"""Tests for the Session state dataclass."""
from persona_installer.state import Session


def test_session_defaults():
    s = Session()
    assert s.host is None
    assert s.port == 22
    assert s.user == "pi"
    assert not s.connected
    assert s.board is None
    assert s.ollama_model == "qwen2.5:3b"
    assert s.whisper_model == "tiny-int8"
    assert s.piper_voice == "de_DE-thorsten-low"
    assert s.install_ollama is True
    assert s.install_whisper is True
    assert s.install_piper is True
    assert s.install_openwakeword is True


def test_connection_label_not_connected():
    s = Session()
    label = s.connection_label()
    assert "nicht verbunden" in label
    assert "not connected" in label


def test_connection_label_connected():
    s = Session(host="192.168.1.100", port=22, user="pi", connected=True)
    assert s.connection_label() == "pi@192.168.1.100:22"


def test_board_field():
    s = Session(board="rpi_hailo")
    assert s.board == "rpi_hailo"
    s.board = "q6a_armbian"
    assert s.board == "q6a_armbian"


def test_board_values_valid():
    for board in ("rpi_hailo", "q6a_armbian"):
        s = Session(board=board)
        assert s.board == board


def test_wyoming_info_contains_host():
    s = Session(host="10.0.0.5", connected=True, ollama_model="qwen2.5:7b")
    info = s.wyoming_info()
    assert "10.0.0.5" in info
    assert "10300" in info   # whisper
    assert "10200" in info   # piper
    assert "10400" in info   # oww
    assert "11434" in info   # ollama
    assert "qwen2.5:7b" in info


def test_wyoming_info_no_host():
    s = Session()
    info = s.wyoming_info()
    assert "unbekannt" in info or "unknown" in info

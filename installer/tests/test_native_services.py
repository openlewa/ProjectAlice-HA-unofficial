"""The voice stack is native systemd, with no Docker left in the installer."""
from pathlib import Path

INSTALLER = Path(__file__).resolve().parents[1]
ANSIBLE = INSTALLER / "ansible"
ROLE = ANSIBLE / "roles" / "voice_stack"

_DOCKER_MARKERS = (
    "community.docker",
    "docker-compose",
    "docker_compose",
    "get.docker.com",
    "docker-ce",
)


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_no_docker_references_in_installer():
    roots = [
        ANSIBLE,
        INSTALLER / "persona_installer",
        INSTALLER / "install.sh",
        INSTALLER / "README.md",
    ]
    hits: list[str] = []
    for root in roots:
        files = [root] if root.is_file() else root.rglob("*")
        for path in files:
            if not path.is_file() or path.suffix in {".pyc"}:
                continue
            if "__pycache__" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="replace").lower()
            for marker in _DOCKER_MARKERS:
                if marker in text:
                    hits.append(f"{path.relative_to(INSTALLER)}: {marker}")
    assert hits == []


def test_no_requirements_yml_for_collections():
    assert not (ANSIBLE / "requirements.yml").exists()
    assert not (INSTALLER / "requirements.yml").exists()


def test_whisper_unit_uses_pip_cli():
    text = _text(ROLE / "templates" / "wyoming-faster-whisper.service.j2")
    assert "wyoming-faster-whisper" in text
    assert "--stt-library faster-whisper" in text
    assert "--model {{ whisper_model }}" in text
    assert "--uri tcp://0.0.0.0:{{ wyoming_whisper_port }}" in text
    assert "--data-dir {{ stack_dir }}/whisper/data" in text
    assert "--download-dir {{ stack_dir }}/whisper/data" in text
    assert "User={{ persona_user }}" in text


def test_piper_unit_uses_voice_and_port():
    text = _text(ROLE / "templates" / "wyoming-piper.service.j2")
    assert "wyoming-piper" in text
    assert "--voice {{ piper_voice }}" in text
    assert "--uri tcp://0.0.0.0:{{ wyoming_piper_port }}" in text
    assert "--download-dir {{ stack_dir }}/piper/data" in text


def test_openwakeword_unit_uses_custom_model_dir():
    text = _text(ROLE / "templates" / "wyoming-openwakeword.service.j2")
    assert "wyoming-openwakeword" in text
    assert "--uri tcp://0.0.0.0:{{ wyoming_oww_port }}" in text
    assert "--custom-model-dir {{ stack_dir }}/openwakeword/data" in text
    assert "--preload-model" not in text


def test_hailo_ollama_unit_binds_ollama_port():
    text = _text(ROLE / "templates" / "hailo-ollama.service.j2")
    assert "OLLAMA_HOST=0.0.0.0:{{ ollama_port }}" in text
    assert "ExecStart={{ hailo_ollama_executable }}" in text
    assert "serve" not in text.split("ExecStart", 1)[1]


def test_role_tasks_install_venvs_and_systemd():
    text = _text(ROLE / "tasks" / "main.yml")
    assert "python3 -m venv" in text
    assert "uv venv --python" in text
    assert "wyoming-faster-whisper" in text
    assert "ansible.builtin.systemd" in text
    assert "ollama.com/install.sh" in text
    assert "/opt/persona-shell" in _text(ROLE / "defaults" / "main.yml")


def test_handlers_restart_systemd_units():
    text = _text(ROLE / "handlers" / "main.yml")
    for unit in ("wyoming-faster-whisper", "wyoming-piper", "wyoming-openwakeword", "ollama"):
        assert f"name: {unit}" in text
    assert "state: restarted" in text


def test_service_menu_uses_systemctl():
    manage = _text(INSTALLER / "persona_installer" / "menus" / "manage.py")
    logs = _text(INSTALLER / "persona_installer" / "menus" / "logs.py")
    assert "systemctl" in manage
    assert "journalctl -u {_UNIT[source]}" in logs or "journalctl -u" in logs
    assert "wyoming-faster-whisper" in logs

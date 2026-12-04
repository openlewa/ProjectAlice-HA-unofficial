"""Install and update menus for the AI voice stack."""
from __future__ import annotations

import click
from InquirerPy import inquirer
from InquirerPy.base.control import Choice
from InquirerPy.validator import EmptyInputValidator

from persona_installer.ansible_runner import AnsibleRunner
from persona_installer.state import Session
from persona_installer.utils import (
    BOARD_CHOICES,
    BOARD_DEFAULT_STACK_DIR,
    BOARD_DEFAULT_USER,
    OLLAMA_MODELS,
    PIPER_VOICES,
    WHISPER_MODELS,
    abort_if_not_connected,
    print_error,
    print_info,
    print_success,
    print_warn,
)

_NO_EMPTY = "Darf nicht leer sein / Must not be empty"


def _select_board(session: Session) -> bool:
    """
    Hard requirement: select the target board before install.
    Returns False if the user cancelled.
    """
    click.echo()
    click.secho("  ── Ziel-Board / Target board ──────────────────────────────", bold=True)
    click.echo(
        "  Wähle das Board. Die Wahl steuert OS-spezifische Ansible-Rollen,\n"
        "  Beschleunigungs-Setup (Hailo / Vulkan) und Standard-Einstellungen.\n\n"
        "  Select the target board. The choice drives board-specific Ansible\n"
        "  roles, acceleration setup (Hailo / Vulkan), and default settings.\n"
    )

    board = inquirer.select(
        message="Board:",
        choices=[
            Choice(value="rpi_hailo",   name=BOARD_CHOICES["rpi_hailo"]),
            Choice(value="q6a_armbian", name=BOARD_CHOICES["q6a_armbian"]),
            Choice(value=None,          name="Abbrechen / Cancel"),
        ],
    ).execute()

    if board is None:
        return False

    session.board = board
    # Update dependent defaults
    session.user = BOARD_DEFAULT_USER.get(board, session.user)
    session.stack_dir = BOARD_DEFAULT_STACK_DIR.get(board, session.stack_dir)
    return True


def menu_install(session: Session) -> None:
    """Full AI stack install flow."""
    click.clear()
    click.secho("  KI-Stack installieren / Install AI voice stack", bold=True)

    if abort_if_not_connected(session):
        return

    if not _select_board(session):
        return

    # ── LLM model ────────────────────────────────────────────────────────
    click.echo()
    click.secho("  ── LLM Modell / LLM model (Ollama / Qwen) ──", bold=True)
    ollama_model = inquirer.select(
        message="Qwen-Modell / Qwen model:",
        choices=[Choice(value=k, name=v) for k, v in OLLAMA_MODELS.items()],
        default="qwen2.5:3b" if session.board == "q6a_armbian" else "qwen2.5:1.5b",
    ).execute()
    session.ollama_model = ollama_model

    # ── STT model ────────────────────────────────────────────────────────
    click.echo()
    click.secho("  ── STT Modell / STT model (Whisper) ──", bold=True)
    whisper_model = inquirer.select(
        message="Whisper-Modell / Whisper model:",
        choices=[Choice(value=k, name=v) for k, v in WHISPER_MODELS.items()],
        default="tiny-int8",
    ).execute()
    session.whisper_model = whisper_model

    # ── TTS voice ────────────────────────────────────────────────────────
    click.echo()
    click.secho("  ── TTS Stimme / TTS voice (Piper) ──", bold=True)
    piper_voice = inquirer.select(
        message="Piper-Stimme / Piper voice:",
        choices=[Choice(value=k, name=v) for k, v in PIPER_VOICES.items()],
        default="de_DE-thorsten-low",
    ).execute()
    session.piper_voice = piper_voice

    # ── Service toggles ──────────────────────────────────────────────────
    click.echo()
    click.secho("  ── Dienste / Services ──", bold=True)
    session.install_ollama = inquirer.confirm(
        message="Ollama (LLM) installieren?",
        default=True,
    ).execute()
    session.install_whisper = inquirer.confirm(
        message="wyoming-faster-whisper (STT) installieren?",
        default=True,
    ).execute()
    session.install_piper = inquirer.confirm(
        message="wyoming-piper (TTS) installieren?",
        default=True,
    ).execute()
    session.install_openwakeword = inquirer.confirm(
        message="wyoming-openwakeword (Weckwort / Wake word) installieren?",
        default=True,
    ).execute()

    # ── Stack directory ───────────────────────────────────────────────────
    stack_dir = inquirer.text(
        message="Stack-Verzeichnis auf dem Gerät / Stack directory on device:",
        default=session.stack_dir,
        validate=EmptyInputValidator(_NO_EMPTY),
    ).execute()
    session.stack_dir = stack_dir

    # ── Summary ───────────────────────────────────────────────────────────
    click.echo()
    click.secho("  ── Zusammenfassung / Summary ──", bold=True)
    _print_summary(session)

    _print_acceleration_note(session.board)

    confirm = inquirer.confirm(
        message="Installation starten? / Start installation?",
        default=True,
    ).execute()

    if not confirm:
        print_warn("Installation abgebrochen / Cancelled.")
        click.pause("  [Enter]")
        return

    runner = AnsibleRunner(session)
    rc = runner.run_install()
    if rc == 0:
        print_success("Installation abgeschlossen / Installation complete!")
        click.echo()
        click.secho("  Wyoming-Verbindungsinfos für Home Assistant:", bold=True)
        click.echo(session.wyoming_info())
    else:
        print_error(f"Ansible Fehlercode / error code {rc}.")

    click.pause("  [Enter]")


def menu_update(session: Session) -> None:
    """Update the AI stack (re-pull models, restart containers)."""
    click.clear()
    click.secho("  KI-Stack aktualisieren / Update AI voice stack", bold=True)

    if abort_if_not_connected(session):
        return

    if not session.board:
        if not _select_board(session):
            return

    click.echo()
    print_info(f"Verbunden / Connected: {session.connection_label()}")
    print_info(f"Board: {BOARD_CHOICES.get(session.board or '', session.board)}")

    confirm = inquirer.confirm(
        message="KI-Stack jetzt aktualisieren? / Update AI stack now?",
        default=True,
    ).execute()

    if not confirm:
        print_warn("Abgebrochen / Cancelled.")
        click.pause("  [Enter]")
        return

    runner = AnsibleRunner(session)
    rc = runner.run_update()
    if rc == 0:
        print_success("Aktualisierung abgeschlossen / Update complete!")
    else:
        print_error(f"Ansible Fehlercode / error code {rc}.")

    click.pause("  [Enter]")


def menu_model_selection(session: Session) -> None:
    """Interactive model selection without re-running the install."""
    click.clear()
    click.secho("  Modelle verwalten / Manage models", bold=True)

    if abort_if_not_connected(session):
        return

    action = inquirer.select(
        message="Aktion / Action:",
        choices=[
            Choice(value="pull_llm",     name="Ollama-Modell herunterladen / Pull Ollama model"),
            Choice(value="switch_llm",   name="Ollama-Modell wechseln / Switch Ollama model"),
            Choice(value="switch_stt",   name="Whisper-Modell wechseln / Switch Whisper model"),
            Choice(value="switch_tts",   name="Piper-Stimme wechseln / Switch Piper voice"),
            Choice(value=None,           name="Zurück / Back"),
        ],
    ).execute()

    if action is None:
        return

    if action in ("pull_llm", "switch_llm"):
        model = inquirer.select(
            message="Modell wählen / Select model:",
            choices=[Choice(value=k, name=v) for k, v in OLLAMA_MODELS.items()],
            default=session.ollama_model,
        ).execute()
        session.ollama_model = model
        runner = AnsibleRunner(session)
        rc = runner.run_adhoc(
            "ansible.builtin.command",
            f"ollama pull {model}",
        )
        if rc == 0:
            print_success(f"Modell {model} heruntergeladen / downloaded.")
        else:
            print_error(f"Fehler / Error (code {rc}).")

    elif action == "switch_stt":
        session.whisper_model = inquirer.select(
            message="Whisper-Modell:",
            choices=[Choice(value=k, name=v) for k, v in WHISPER_MODELS.items()],
            default=session.whisper_model,
        ).execute()
        print_info(
            f"Whisper-Modell gespeichert. Beim nächsten Update wird es angewendet.\n"
            f"Model saved. It will be applied on next update run."
        )

    elif action == "switch_tts":
        session.piper_voice = inquirer.select(
            message="Piper-Stimme / Piper voice:",
            choices=[Choice(value=k, name=v) for k, v in PIPER_VOICES.items()],
            default=session.piper_voice,
        ).execute()
        print_info("Stimme gespeichert / Voice saved. Run update to apply.")

    click.pause("  [Enter]")


# ── Helpers ───────────────────────────────────────────────────────────────


def _print_summary(session: Session) -> None:
    rows = [
        ("Ziel / Target",             session.connection_label()),
        ("Board",                      BOARD_CHOICES.get(session.board or "", session.board or "?")),
        ("Stack-Verz. / Stack dir",   session.stack_dir),
        ("LLM Modell / LLM model",    session.ollama_model),
        ("STT Modell / STT model",    session.whisper_model),
        ("TTS Stimme / TTS voice",    session.piper_voice),
        ("Ollama",                     "ja / yes" if session.install_ollama else "nein / no"),
        ("Whisper (STT)",              "ja / yes" if session.install_whisper else "nein / no"),
        ("Piper (TTS)",                "ja / yes" if session.install_piper else "nein / no"),
        ("openWakeWord",               "ja / yes" if session.install_openwakeword else "nein / no"),
    ]
    for label, value in rows:
        click.echo(f"  {label:<42} {value}")
    click.echo()


def _print_acceleration_note(board: str | None) -> None:
    if board == "rpi_hailo":
        click.secho(
            "  Beschleunigung / Acceleration (Hailo-10H, 40 TOPS, 8 GB LPDDR4X):\n"
            "  • hailo-ollama: Hailo-10H beschleunigt Qwen2.5-1.5B – gleiche HTTP-API\n"
            "    wie standard Ollama. Fallback auf CPU (Cortex-A76 ARM NEON).\n"
            "  • hailo-apps: Whisper-Base (HEF, Hailo). Whisper-Small benötigt\n"
            "    HailoRT 5.2.0 (manuell aus Hailo Developer Zone).\n"
            "  • Wyoming-openWakeWord: CPU; Hailo-Wake-Word geplant, noch nicht\n"
            "    in offiziellen Wyoming-Images.\n"
            "  • TTS (Piper): CPU; schnell genug auf A76.",
            fg="bright_black",
        )
    elif board == "q6a_armbian":
        click.secho(
            "  Beschleunigung / Acceleration (QCS6490):\n"
            "  • Hexagon v68 NPU (QAIRT): funktioniert auf Armbian (bestätigt 2025/2026).\n"
            "    Benötigt Radxa DSP-Firmware + FastRPC; Whisper QNN context optional.\n"
            "    Quelle: github.com/vladisUl/npu_runtime_armbian\n"
            "  • LLM (Qwen via Ollama): CPU (ARM NEON, 4× Kryo Gold A78);\n"
            "    llama.cpp hat keinen QNN-Backend.\n"
            "  • Adreno 643L / Vulkan (Mesa Turnip): für zukünftigen Ollama GPU-Offload.",
            fg="bright_black",
        )
    click.echo()

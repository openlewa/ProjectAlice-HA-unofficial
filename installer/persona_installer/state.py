"""Session state shared across CLI commands via Click context."""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Session:
    # ── SSH connection ──────────────────────────────────────────────────
    host: Optional[str] = None
    port: int = 22
    user: str = "pi"
    password: Optional[str] = None
    key_path: Optional[str] = None
    connected: bool = False

    # ── Board selection ─────────────────────────────────────────────────
    # "rpi_hailo"   = Raspberry Pi 5 + AI HAT (Hailo-8L), Raspberry Pi OS
    # "q6a_armbian" = Radxa Dragon Q6A (QCS6490 / 12 GB), Armbian
    board: Optional[str] = None

    # ── AI stack configuration ──────────────────────────────────────────
    stack_dir: str = "/home/pi/persona-voice-stack"
    ollama_model: str = "qwen2.5:3b"
    whisper_model: str = "tiny-int8"
    piper_voice: str = "de_DE-thorsten-low"

    install_ollama: bool = True
    install_whisper: bool = True
    install_piper: bool = True
    install_openwakeword: bool = True

    def connection_label(self) -> str:
        if not self.connected or not self.host:
            return "nicht verbunden / not connected"
        return f"{self.user}@{self.host}:{self.port}"

    def wyoming_info(self) -> str:
        """Return Wyoming connection strings for HA configuration."""
        if not self.host:
            return "(host unbekannt / unknown)"
        lines = [
            f"  STT  (Faster Whisper): {self.host}:10300",
            f"  TTS  (Piper):          {self.host}:10200",
            f"  Wake (openWakeWord):   {self.host}:10400",
            f"  LLM  (Ollama):         http://{self.host}:11434  model={self.ollama_model}",
        ]
        return "\n".join(lines)

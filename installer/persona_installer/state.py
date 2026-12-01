"""Session state shared across CLI commands via Click context."""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Session:
    host: Optional[str] = None
    port: int = 22
    user: str = "pi"
    password: Optional[str] = None
    key_path: Optional[str] = None
    connected: bool = False
    target_os: Optional[str] = None  # "rpi_os" | "armbian"
    ha_config_dir: str = "/home/pi/homeassistant"
    ha_version: str = "stable"
    initial_persona: str = "redqueen"
    install_containment_skill: bool = True

    def connection_label(self) -> str:
        if not self.connected or not self.host:
            return "nicht verbunden / not connected"
        return f"{self.user}@{self.host}:{self.port}"

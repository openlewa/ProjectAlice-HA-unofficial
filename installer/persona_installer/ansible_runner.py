"""Wrapper that builds and executes Ansible playbook commands."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from persona_installer.state import Session
from persona_installer.utils import print_error, print_info


_PKG_DIR = Path(__file__).parent
_ANSIBLE_DIR = _PKG_DIR.parent / "ansible"


class AnsibleRunner:
    """Build and run ``ansible-playbook`` commands from a Session."""

    def __init__(self, session: Session, ansible_dir: Optional[Path] = None) -> None:
        self.session = session
        self.ansible_dir = ansible_dir or _ANSIBLE_DIR

    # ── Public API ────────────────────────────────────────────────────────

    def syntax_check(self) -> int:
        """Run ``ansible-playbook --syntax-check``."""
        cmd = self._base_cmd(self._evars_args())
        cmd.append("--syntax-check")
        return self._run(cmd, inventory=None)

    def run_install(self, local: bool = False) -> int:
        """Full install: common + voice_stack."""
        inventory = self._localhost_inventory() if local else self._write_inventory()
        become_flag = ["--become"] if local else ["--ask-become-pass"]
        cmd = self._base_cmd(self._evars_args()) + ["--tags", "full"] + become_flag
        return self._run(cmd, inventory=inventory)

    def run_update(self, local: bool = False) -> int:
        """Update: re-pull Ollama model + restart Wyoming containers."""
        inventory = self._localhost_inventory() if local else self._write_inventory()
        become_flag = ["--become"] if local else ["--ask-become-pass"]
        cmd = self._base_cmd(self._evars_args()) + ["--tags", "update"] + become_flag
        return self._run(cmd, inventory=inventory)

    def _localhost_inventory(self) -> Path:
        """Return path to the pre-shipped localhost inventory (for local mode)."""
        path = self.ansible_dir / "inventory_localhost.ini"
        if not path.exists():
            # Fallback: write a minimal localhost inventory
            tmp = tempfile.NamedTemporaryFile(
                mode="w", suffix=".ini", prefix="persona_local_inv_", delete=False
            )
            tmp.write("[persona_shell_target]\nlocalhost ansible_connection=local\n")
            tmp.flush()
            tmp.close()
            return Path(tmp.name)
        return path

    def run_adhoc(self, module: str, args: str) -> int:
        """Run an ad-hoc ansible command against the host."""
        inventory = self._write_inventory()
        binary = shutil.which("ansible") or "ansible"
        cmd = [
            binary, "persona_shell_target",
            "-i", str(inventory),
            "-m", module,
            "-a", args,
        ]
        return self._run(cmd, inventory=None, cleanup_path=inventory)

    # ── Inventory ─────────────────────────────────────────────────────────

    def build_inventory(self) -> str:
        """Return the INI inventory string for the current session."""
        s = self.session
        lines = [
            "[persona_shell_target]",
            f"{s.host} ansible_port={s.port} ansible_user={s.user}",
            "",
            "[persona_shell_target:vars]",
            f"board={s.board or 'rpi_hailo'}",
            f"stack_dir={s.stack_dir}",
            f"ollama_model={s.ollama_model}",
            f"whisper_model={s.whisper_model}",
            f"piper_voice={s.piper_voice}",
            f"install_ollama={'true' if s.install_ollama else 'false'}",
            f"install_whisper={'true' if s.install_whisper else 'false'}",
            f"install_piper={'true' if s.install_piper else 'false'}",
            f"install_openwakeword={'true' if s.install_openwakeword else 'false'}",
        ]
        if s.password:
            lines.append(f"ansible_ssh_pass={s.password}")
        if s.key_path:
            lines.append(f"ansible_ssh_private_key_file={s.key_path}")
        return "\n".join(lines) + "\n"

    def _write_inventory(self) -> Path:
        content = self.build_inventory()
        tmp = tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".ini",
            prefix="persona_installer_inv_",
            delete=False,
        )
        tmp.write(content)
        tmp.flush()
        tmp.close()
        return Path(tmp.name)

    # ── Helpers ───────────────────────────────────────────────────────────

    def _base_cmd(self, extra: list[str]) -> list[str]:
        playbook = str(self.ansible_dir / "site.yml")
        binary = shutil.which("ansible-playbook") or "ansible-playbook"
        return [binary, playbook] + extra

    def _evars_args(self) -> list[str]:
        s = self.session
        evars = " ".join([
            f"board={s.board or 'rpi_hailo'}",
            f"stack_dir={s.stack_dir}",
            f"ollama_model={s.ollama_model}",
            f"whisper_model={s.whisper_model}",
            f"piper_voice={s.piper_voice}",
            f"install_ollama={'true' if s.install_ollama else 'false'}",
            f"install_whisper={'true' if s.install_whisper else 'false'}",
            f"install_piper={'true' if s.install_piper else 'false'}",
            f"install_openwakeword={'true' if s.install_openwakeword else 'false'}",
        ])
        return ["-e", evars]

    def _run(self, cmd: list[str], inventory: Optional[Path],
             cleanup_path: Optional[Path] = None) -> int:
        full_cmd = list(cmd)
        if inventory:
            # Insert -i after the binary+playbook (positions 0 and 1)
            full_cmd[2:2] = ["-i", str(inventory)]

        print_info("Führe aus / Running: " + " ".join(full_cmd))
        try:
            result = subprocess.run(
                full_cmd,
                cwd=str(self.ansible_dir),
                env={**os.environ, "ANSIBLE_FORCE_COLOR": "1"},
            )
            return result.returncode
        except FileNotFoundError:
            print_error("ansible-playbook nicht gefunden / not found. Install Ansible.")
            return 127
        finally:
            for p in [inventory, cleanup_path]:
                if p and p.exists():
                    p.unlink(missing_ok=True)

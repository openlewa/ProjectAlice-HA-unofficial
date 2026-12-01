"""Wrapper that builds and executes Ansible playbook commands."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

import click

from persona_installer.state import Session
from persona_installer.utils import print_error, print_info, print_warn


# Resolve the ansible/ directory relative to this package
_PKG_DIR = Path(__file__).parent
_ANSIBLE_DIR = _PKG_DIR.parent / "ansible"


class AnsibleRunner:
    """Build and run ``ansible-playbook`` commands from a Session object."""

    def __init__(self, session: Session, ansible_dir: Optional[Path] = None) -> None:
        self.session = session
        self.ansible_dir = ansible_dir or _ANSIBLE_DIR

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def syntax_check(self) -> int:
        """Run ``ansible-playbook --syntax-check`` and return the exit code."""
        cmd = self._base_cmd(["--syntax-check"])
        return self._run(cmd, inventory=None)

    def run_install(self) -> int:
        """Run the full site.yml install playbook."""
        inventory_path = self._write_inventory()
        cmd = self._base_cmd(
            self._extra_vars_args() + ["--ask-become-pass"]
        )
        return self._run(cmd, inventory=inventory_path)

    def run_update(self) -> int:
        """Run site.yml with the ``update`` tag only."""
        inventory_path = self._write_inventory()
        cmd = self._base_cmd(
            self._extra_vars_args() + ["--tags", "update", "--ask-become-pass"]
        )
        return self._run(cmd, inventory=inventory_path)

    def run_adhoc(self, module: str, args: str) -> int:
        """Run an ad-hoc ansible command against the host."""
        inventory_path = self._write_inventory()
        cmd = [
            "ansible",
            "persona_shell_target",
            "-i", str(inventory_path),
            "-m", module,
            "-a", args,
        ]
        cmd.extend(self._connection_flags())
        return self._run(cmd, inventory=None)

    # ------------------------------------------------------------------
    # Inventory generation
    # ------------------------------------------------------------------

    def build_inventory(self) -> str:
        """Return the INI inventory string for the current session."""
        s = self.session
        lines = [
            "[persona_shell_target]",
            f"{s.host} ansible_port={s.port} ansible_user={s.user}",
            "",
            f"[persona_shell_target:vars]",
            f"target_os={s.target_os or 'rpi_os'}",
            f"ha_config_dir={s.ha_config_dir}",
            f"ha_version={s.ha_version}",
            f"initial_persona={s.initial_persona}",
            f"install_containment_skill={'true' if s.install_containment_skill else 'false'}",
        ]
        if s.password:
            lines.append(f"ansible_ssh_pass={s.password}")
        if s.key_path:
            lines.append(f"ansible_ssh_private_key_file={s.key_path}")
        return "\n".join(lines) + "\n"

    def _write_inventory(self) -> Path:
        """Write a temporary inventory file and return its path."""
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

    # ------------------------------------------------------------------
    # Command helpers
    # ------------------------------------------------------------------

    def _base_cmd(self, extra: list[str]) -> list[str]:
        playbook = str(self.ansible_dir / "site.yml")
        cmd = [sys.executable, "-m", "ansible", playbook]
        # Prefer the real ansible-playbook binary if it exists
        import shutil
        binary = shutil.which("ansible-playbook")
        if binary:
            cmd = [binary, playbook]
        return cmd + extra

    def _connection_flags(self) -> list[str]:
        flags = []
        s = self.session
        if s.key_path:
            flags += ["--private-key", s.key_path]
        if s.password:
            flags += ["-e", f"ansible_ssh_pass={s.password}"]
        return flags

    def _extra_vars_args(self) -> list[str]:
        s = self.session
        evars = (
            f"target_os={s.target_os or 'rpi_os'} "
            f"ha_config_dir={s.ha_config_dir} "
            f"ha_version={s.ha_version} "
            f"initial_persona={s.initial_persona} "
            f"install_containment_skill={'true' if s.install_containment_skill else 'false'}"
        )
        return ["-e", evars]

    def _run(self, cmd: list[str], inventory: Optional[Path]) -> int:
        """Execute *cmd*, optionally injecting the inventory flag, stream output."""
        full_cmd = list(cmd)
        if inventory:
            full_cmd[1:1] = ["-i", str(inventory)]  # insert after binary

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
            if inventory and inventory.exists():
                inventory.unlink(missing_ok=True)

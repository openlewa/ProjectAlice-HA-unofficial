"""Image build menu: build a ready-to-flash AI device image."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import click
from InquirerPy import inquirer
from InquirerPy.base.control import Choice

from persona_installer.state import Session
from persona_installer.utils import (
    BOARD_CHOICES,
    OLLAMA_MODELS,
    PIPER_VOICES,
    WHISPER_MODELS,
    print_error,
    print_info,
    print_success,
    print_warn,
)

_IMAGE_BUILD_DIR = Path(__file__).parent.parent.parent / "image_build"


def menu_build_image(session: Session) -> None:
    """Interactive image-build flow."""
    click.clear()
    click.secho("  Flash-Image erstellen / Build flash image", bold=True)
    click.echo()
    click.secho(
        "  Erstellt ein fertiges Image, das direkt auf das Gerät geflasht\n"
        "  werden kann, ohne weiteres SSH-Setup.\n"
        "  Creates a ready-to-flash image with all settings baked in.\n",
        fg="bright_black",
    )

    # ── Board selection ───────────────────────────────────────────────────
    board = inquirer.select(
        message="Ziel-Board / Target board:",
        choices=[
            Choice(value="rpi_hailo",   name=BOARD_CHOICES["rpi_hailo"]),
            Choice(value="q6a_armbian", name=BOARD_CHOICES["q6a_armbian"]),
            Choice(value=None,          name="Abbrechen / Cancel"),
        ],
    ).execute()

    if board is None:
        return

    session.board = board

    # ── Base image ────────────────────────────────────────────────────────
    if board == "rpi_hailo":
        click.secho(
            "\n  Benötigt: Raspberry Pi OS Bookworm 64-bit Lite-Image (.img oder .img.xz)\n"
            "  Download: https://www.raspberrypi.com/software/operating-systems/\n"
            "  Needs: Raspberry Pi OS Bookworm 64-bit Lite image (.img or .img.xz)\n",
            fg="bright_black",
        )
    else:
        click.secho(
            "\n  Benötigt: Armbian Q6A UFS-Image (Dateiname enthält '-ufs')\n"
            "  Download: https://www.armbian.com/radxa-dragon-q6a/\n"
            "  WARNUNG: Erfordert root + qemu-user-static für AArch64-Chroot.\n"
            "  Needs: Armbian Q6A UFS image (filename contains '-ufs')\n",
            fg="bright_black",
        )

    image_path = inquirer.filepath(
        message="Pfad zum Basis-Image / Base image path:",
        default=str(Path.home() / "Downloads"),
    ).execute()

    if not Path(image_path).exists():
        print_error(f"Image nicht gefunden / Image not found: {image_path}")
        click.pause("  [Enter]")
        return

    # ── Output path ───────────────────────────────────────────────────────
    default_output = f"persona-shell-{'rpi' if board == 'rpi_hailo' else 'q6a'}.img"
    output_path = inquirer.text(
        message="Ausgabe-Image / Output image:",
        default=str(Path.home() / default_output),
    ).execute()

    # ── Model selection ───────────────────────────────────────────────────
    ollama_model = inquirer.select(
        message="Ollama Modell / Ollama model (wird beim ersten Boot geladen / downloaded on first boot):",
        choices=[Choice(value=k, name=v) for k, v in OLLAMA_MODELS.items()],
        default="qwen2.5:1.5b" if board == "rpi_hailo" else "qwen2.5:3b",
    ).execute()

    whisper_model = inquirer.select(
        message="Whisper Modell / Whisper model:",
        choices=[Choice(value=k, name=v) for k, v in WHISPER_MODELS.items()],
        default="tiny-int8",
    ).execute()

    piper_voice = inquirer.select(
        message="Piper Stimme / Piper voice:",
        choices=[Choice(value=k, name=v) for k, v in PIPER_VOICES.items()],
        default="de_DE-thorsten-low",
    ).execute()

    # ── WiFi (RPi only) ───────────────────────────────────────────────────
    wifi_ssid = ""
    wifi_password = ""
    if board == "rpi_hailo":
        config_wifi = inquirer.confirm(
            message="WLAN konfigurieren? / Configure Wi-Fi?",
            default=False,
        ).execute()
        if config_wifi:
            wifi_ssid = inquirer.text(message="WLAN-Name / Wi-Fi SSID:").execute()
            wifi_password = inquirer.secret(
                message="WLAN-Passwort / Wi-Fi password:",
                transformer=lambda _: "••••••••",
            ).execute()

    # ── QAIRT (Q6A only) ──────────────────────────────────────────────────
    install_qairt = False
    if board == "q6a_armbian":
        install_qairt = inquirer.confirm(
            message="QAIRT NPU-Runtime installieren? / Install QAIRT NPU runtime? (optional, adds time)",
            default=False,
        ).execute()

    # ── Summary ───────────────────────────────────────────────────────────
    click.echo()
    click.secho("  ── Zusammenfassung / Summary ──", bold=True)
    rows = [
        ("Board",                   BOARD_CHOICES.get(board, board)),
        ("Basis-Image / Base",      image_path),
        ("Ausgabe / Output",        output_path),
        ("Ollama Modell",           ollama_model),
        ("Whisper Modell",          whisper_model),
        ("Piper Stimme",            piper_voice),
    ]
    if wifi_ssid:
        rows.append(("WLAN / Wi-Fi SSID", wifi_ssid))
    if board == "q6a_armbian":
        rows.append(("QAIRT NPU", "ja / yes" if install_qairt else "nein / no"))
    for label, value in rows:
        click.echo(f"  {label:<40} {value}")

    _print_bake_vs_firstboot_note(board)

    click.echo()
    if board == "q6a_armbian":
        click.secho(
            "  HINWEIS / NOTE: Q6A-Image-Build benötigt root-Rechte (losetup),\n"
            "  QEMU user-static und dauert mehrere Minuten.\n"
            "  Q6A image build requires root (losetup), QEMU user-static,\n"
            "  and takes several minutes.\n",
            fg="yellow",
        )

    confirm = inquirer.confirm(
        message="Image-Build starten? / Start image build?",
        default=True,
    ).execute()

    if not confirm:
        print_warn("Abgebrochen / Cancelled.")
        click.pause("  [Enter]")
        return

    _run_image_build(
        board=board,
        image_path=image_path,
        output_path=output_path,
        ollama_model=ollama_model,
        whisper_model=whisper_model,
        piper_voice=piper_voice,
        wifi_ssid=wifi_ssid,
        wifi_password=wifi_password,
        install_qairt=install_qairt,
    )


def _run_image_build(
    board: str,
    image_path: str,
    output_path: str,
    ollama_model: str,
    whisper_model: str,
    piper_voice: str,
    wifi_ssid: str = "",
    wifi_password: str = "",
    install_qairt: bool = False,
) -> None:
    if board == "rpi_hailo":
        script = _IMAGE_BUILD_DIR / "rpi" / "build-image.sh"
        cmd = [
            "sudo", str(script),
            f"--image={image_path}",
            f"--output={output_path}",
            f"--ollama-model={ollama_model}",
            f"--whisper-model={whisper_model}",
            f"--piper-voice={piper_voice}",
            "--non-interactive",
        ]
        if wifi_ssid:
            cmd += [f"--wifi-ssid={wifi_ssid}", f"--wifi-password={wifi_password}"]
    else:
        script = _IMAGE_BUILD_DIR / "q6a" / "build-image.sh"
        cmd = [
            "sudo", str(script),
            f"--image={image_path}",
            f"--output={output_path}",
            f"--ollama-model={ollama_model}",
            f"--whisper-model={whisper_model}",
            f"--piper-voice={piper_voice}",
            "--non-interactive",
        ]
        if install_qairt:
            cmd.append("--install-qairt")

    if not script.exists():
        print_error(f"Build-Script nicht gefunden / Build script not found:\n  {script}")
        click.pause("  [Enter]")
        return

    print_info("Starte Image-Build … / Starting image build …")
    print_info("Befehl / Command: " + " ".join(cmd))
    click.echo()

    rc = subprocess.run(cmd, env={**os.environ}).returncode
    click.echo()
    if rc == 0:
        print_success(f"Image erstellt / Image created: {output_path}")
        _print_flash_instructions(board, output_path)
    else:
        print_error(f"Build fehlgeschlagen / Build failed (exit code {rc}).")

    click.pause("  [Enter]")


def _print_bake_vs_firstboot_note(board: str) -> None:
    click.echo()
    click.secho("  Was ins Image eingebacken wird / What gets baked in:", bold=True)
    click.echo("    ✓ hailo-all (Hailo-10H Treiber)" if board == "rpi_hailo" else
               "    ✓ mesa-vulkan-drivers (Adreno Vulkan)")
    click.echo("    ✓ Docker + Docker Compose")
    click.echo("    ✓ Ollama-Binärdatei / Ollama binary")
    click.echo("    ✓ docker-compose.yml (Wyoming-Dienste / services)")
    click.echo("    ✓ First-Boot-Service (zieht Modelle / pulls models)")
    click.echo()
    click.secho("  Erst beim ersten Boot (zu groß zum Einbacken):", bold=True)
    click.echo("    ⏳ Ollama-Modell Download (~1 GB)")
    click.echo("    ⏳ Docker-Images für Wyoming (~500 MB je Dienst)")


def _print_flash_instructions(board: str, output_path: str) -> None:
    click.echo()
    click.secho("  Flashing instructions:", bold=True)
    if board == "rpi_hailo":
        click.echo(
            f"  Raspberry Pi Imager → 'Use custom' → {output_path}\n"
            "  Oder / Or: sudo dd if=" + output_path + " of=/dev/sdX bs=4M status=progress"
        )
    else:
        click.echo(
            "  Q6A (UFS flash via EDL mode):\n"
            "  1. Armbian Imager öffnen / open Armbian Imager\n"
            f"  2. Image wählen: {output_path}\n"
            "  3. EDL-Taste am Q6A halten, USB-C anschließen\n"
            "  Docs: docs.radxa.com/en/dragon/q6a/other-system/armbian"
        )

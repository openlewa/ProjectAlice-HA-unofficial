#!/bin/bash
# build-image.sh – Build a Persona Shell RPi OS image using sdm
#
# Usage:
#   ./build-image.sh [options]
#
# Options:
#   --image PATH          Path to RPi OS base image (.img or .img.xz)
#   --output PATH         Output image path (default: persona-shell-rpi.img)
#   --hostname NAME       Hostname (default: persona-shell)
#   --wifi-ssid SSID      WiFi SSID (optional)
#   --wifi-password PASS  WiFi password (optional)
#   --ollama-model MODEL  Ollama model (default: qwen2.5:1.5b)
#   --whisper-model MODEL Whisper model (default: tiny-int8)
#   --piper-voice VOICE   Piper voice (default: de_DE-thorsten-low)
#   --no-hailo            Skip Hailo driver installation
#   --non-interactive     Skip all prompts
#   --help
#
# Requirements:
#   sdm:  curl -L https://raw.githubusercontent.com/gitbls/sdm/master/EZsdmInstaller | bash
#   sudo: required (sdm mounts images as loop devices)
#   xz:   for decompressing .img.xz files
#
# What gets baked into the image:
#   • hailo-all (Hailo-10H PCIe driver + HailoRT)
#   • hailo-ollama OR standard Ollama binary
#   • Docker + Docker Compose
#   • docker-compose.yml for Wyoming services
#   • First-boot systemd service (pulls models + Docker images on first boot)
#
# What happens at first boot (too large to bake):
#   • Ollama model download (Qwen2.5-1.5B ≈ 1 GB)
#   • Docker image pulls (wyoming-* ≈ 300–600 MB each)
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_SCRIPT="${SCRIPT_DIR}/sdm-plugin-persona-shell.sh"

# ── Defaults ──────────────────────────────────────────────────────────────
IMAGE=""
OUTPUT="persona-shell-rpi.img"
HOSTNAME="persona-shell"
WIFI_SSID=""
WIFI_PASSWORD=""
OLLAMA_MODEL="qwen2.5:1.5b"
WHISPER_MODEL="tiny-int8"
PIPER_VOICE="de_DE-thorsten-low"
INSTALL_HAILO="true"
INSTALL_HAILO_OLLAMA="true"
NON_INTERACTIVE=false

# ── Argument parsing ──────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
    case "$1" in
        --image)          IMAGE="$2"; shift 2 ;;
        --output)         OUTPUT="$2"; shift 2 ;;
        --hostname)       HOSTNAME="$2"; shift 2 ;;
        --wifi-ssid)      WIFI_SSID="$2"; shift 2 ;;
        --wifi-password)  WIFI_PASSWORD="$2"; shift 2 ;;
        --ollama-model)   OLLAMA_MODEL="$2"; shift 2 ;;
        --whisper-model)  WHISPER_MODEL="$2"; shift 2 ;;
        --piper-voice)    PIPER_VOICE="$2"; shift 2 ;;
        --no-hailo)       INSTALL_HAILO="false"; INSTALL_HAILO_OLLAMA="false"; shift ;;
        --non-interactive) NON_INTERACTIVE=true; shift ;;
        --help|-h)
            grep '^#' "$0" | sed 's/^# \?//'
            exit 0 ;;
        *) echo "Unknown option: $1" >&2; exit 1 ;;
    esac
done

# ── Helpers ───────────────────────────────────────────────────────────────
log()  { echo "[persona-shell image] $*"; }
die()  { echo "[persona-shell image] ERROR: $*" >&2; exit 1; }
ask()  { local prompt="$1" default="$2" answer; \
         read -rp "$prompt [$default]: " answer; echo "${answer:-$default}"; }

# ── Pre-flight checks ─────────────────────────────────────────────────────
if [[ $EUID -ne 0 ]]; then
    die "This script must be run as root (sdm requires loop-mount privileges)."
fi

if ! command -v sdm &>/dev/null; then
    die "sdm is not installed. Install with:\n  curl -L https://raw.githubusercontent.com/gitbls/sdm/master/EZsdmInstaller | bash"
fi

# ── Interactive prompts ───────────────────────────────────────────────────
if [[ -z "$IMAGE" && "$NON_INTERACTIVE" == "false" ]]; then
    echo ""
    echo "=== Persona Shell – RPi OS Image Builder ==="
    echo ""
    IMAGE=$(ask "Path to Raspberry Pi OS base image (.img or .img.xz)" "")
    [[ -z "$IMAGE" ]] && die "No image path provided."
    OUTPUT=$(ask "Output image path" "$OUTPUT")
    HOSTNAME=$(ask "Target hostname" "$HOSTNAME")
    WIFI_SSID=$(ask "WiFi SSID (leave empty to skip WiFi)" "")
    [[ -n "$WIFI_SSID" ]] && WIFI_PASSWORD=$(ask "WiFi password" "")
    OLLAMA_MODEL=$(ask "Ollama model" "$OLLAMA_MODEL")
    WHISPER_MODEL=$(ask "Whisper model" "$WHISPER_MODEL")
    PIPER_VOICE=$(ask "Piper voice" "$PIPER_VOICE")
fi

[[ -z "$IMAGE" ]] && die "No image path provided. Use --image."
[[ ! -f "$IMAGE" ]] && die "Image not found: $IMAGE"

# ── Decompress if needed ──────────────────────────────────────────────────
if [[ "$IMAGE" == *.xz ]]; then
    log "Decompressing $IMAGE …"
    xz --decompress --keep --stdout "$IMAGE" > "${IMAGE%.xz}"
    IMAGE="${IMAGE%.xz}"
fi

# ── Copy image to output path ─────────────────────────────────────────────
if [[ "$IMAGE" != "$OUTPUT" ]]; then
    log "Copying $IMAGE → $OUTPUT …"
    cp "$IMAGE" "$OUTPUT"
fi

# ── Build plugin options string ───────────────────────────────────────────
PLUGIN_OPTS="ollama_model=${OLLAMA_MODEL}"
PLUGIN_OPTS+="|whisper_model=${WHISPER_MODEL}"
PLUGIN_OPTS+="|piper_voice=${PIPER_VOICE}"
PLUGIN_OPTS+="|install_hailo=${INSTALL_HAILO}"
PLUGIN_OPTS+="|install_hailo_ollama=${INSTALL_HAILO_OLLAMA}"
PLUGIN_OPTS+="|hostname=${HOSTNAME}"
[[ -n "$WIFI_SSID" ]] && PLUGIN_OPTS+="|wifi_ssid=${WIFI_SSID}|wifi_password=${WIFI_PASSWORD}"

# ── Build sdm command ─────────────────────────────────────────────────────
log "Customizing image with sdm …"
log "Options: $PLUGIN_OPTS"

SDM_CMD=(sdm --customize "$OUTPUT"
    --plugin "${PLUGIN_SCRIPT}:${PLUGIN_OPTS}"
    --plugin system-name:"hostname=${HOSTNAME}"
    --no-expand-root
)

# Add WiFi plugin if SSID provided
if [[ -n "$WIFI_SSID" ]]; then
    SDM_CMD+=(--plugin wlan:"ssid=${WIFI_SSID}|password=${WIFI_PASSWORD}|wifitype=wpa")
fi

"${SDM_CMD[@]}"

log "Image ready: $OUTPUT"
log ""
log "Flash with Raspberry Pi Imager (custom image) or:"
log "  sudo dd if=$OUTPUT of=/dev/sdX bs=4M status=progress conv=fsync"
log ""
log "On first boot, the device will:"
log "  1. Download the Ollama model: $OLLAMA_MODEL"
log "  2. Pull Wyoming Docker images and start services."
log "Connect HA Wyoming integration to <device-ip>:10300/10200/10400"

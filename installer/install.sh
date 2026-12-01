#!/usr/bin/env bash
# install.sh – Persona Shell AI Device Installer Bootstrap
#
# Supports two modes:
#
#   CONTROL MODE (default on non-ARM, or --mode=control):
#     Installs the persona-installer CLI on this machine, then either:
#       a) Builds a ready-to-flash image (--build-image)
#       b) Provisions a remote device over SSH (--host=IP)
#
#   LOCAL MODE (default on ARM device, or --mode=local):
#     Installs Ansible and runs the playbook against localhost.
#     Intended to be run directly on the target device.
#
# Usage:
#   ./install.sh [options]
#
# Options:
#   --mode=control|local          Execution mode (auto-detected if omitted)
#   --board=rpi_hailo|q6a_armbian Board type (auto-detected on the device)
#   --host=IP                     Target IP for control-mode remote provision
#   --build-image                 Build a flash image instead of provisioning
#   --image=PATH                  Base OS image for image build
#   --output=PATH                 Output image path
#   --ollama-model=MODEL          Default: board-specific
#   --whisper-model=MODEL         Default: tiny-int8
#   --piper-voice=VOICE           Default: de_DE-thorsten-low
#   --stack-dir=PATH              Voice stack directory on device
#   --wifi-ssid=SSID              WiFi SSID (image build only)
#   --wifi-password=PASS          WiFi password (image build only)
#   --non-interactive             Skip all prompts; require all needed flags
#   --skip-install                Skip pip install (assume already installed)
#   --help
#
set -euo pipefail

INSTALLER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ── Defaults ──────────────────────────────────────────────────────────────
MODE=""
BOARD=""
HOST=""
BUILD_IMAGE=false
IMAGE_PATH=""
IMAGE_OUTPUT=""
OLLAMA_MODEL=""
WHISPER_MODEL="tiny-int8"
PIPER_VOICE="de_DE-thorsten-low"
STACK_DIR=""
WIFI_SSID=""
WIFI_PASSWORD=""
NON_INTERACTIVE=false
SKIP_INSTALL=false

# ── Colour helpers ────────────────────────────────────────────────────────
_red()    { printf '\033[0;31m%s\033[0m' "$*"; }
_green()  { printf '\033[0;32m%s\033[0m' "$*"; }
_cyan()   { printf '\033[0;36m%s\033[0m' "$*"; }
_yellow() { printf '\033[0;33m%s\033[0m' "$*"; }

log()  { echo "$(_cyan '→') $*"; }
ok()   { echo "$(_green '✓') $*"; }
warn() { echo "$(_yellow '!') $*" >&2; }
die()  { echo "$(_red '✗') ERROR: $*" >&2; exit 1; }
ask()  { local p="$1" d="${2:-}" a; read -rp "  $p [$d]: " a; echo "${a:-$d}"; }

# ── Argument parsing ──────────────────────────────────────────────────────
for arg in "$@"; do
    case "$arg" in
        --mode=*)            MODE="${arg#*=}" ;;
        --board=*)           BOARD="${arg#*=}" ;;
        --host=*)            HOST="${arg#*=}" ;;
        --build-image)       BUILD_IMAGE=true ;;
        --image=*)           IMAGE_PATH="${arg#*=}" ;;
        --output=*)          IMAGE_OUTPUT="${arg#*=}" ;;
        --ollama-model=*)    OLLAMA_MODEL="${arg#*=}" ;;
        --whisper-model=*)   WHISPER_MODEL="${arg#*=}" ;;
        --piper-voice=*)     PIPER_VOICE="${arg#*=}" ;;
        --stack-dir=*)       STACK_DIR="${arg#*=}" ;;
        --wifi-ssid=*)       WIFI_SSID="${arg#*=}" ;;
        --wifi-password=*)   WIFI_PASSWORD="${arg#*=}" ;;
        --non-interactive)   NON_INTERACTIVE=true ;;
        --skip-install)      SKIP_INSTALL=true ;;
        --help|-h)
            grep '^#' "$0" | sed 's/^# \?//'
            exit 0
            ;;
        *)
            die "Unknown option: $arg"
            ;;
    esac
done

# ── Mode auto-detection ───────────────────────────────────────────────────
_detect_mode() {
    local arch; arch=$(uname -m)
    case "$arch" in
        aarch64|arm*) echo "local" ;;
        *)            echo "control" ;;
    esac
}

[[ -z "$MODE" ]] && MODE=$(_detect_mode)

# ── Board auto-detection (local mode) ────────────────────────────────────
_detect_board() {
    local model=""
    [[ -f /proc/device-tree/model ]] && model=$(cat /proc/device-tree/model | tr -d '\0')

    case "$model" in
        *"Raspberry Pi"*) echo "rpi_hailo" ;;
        *"Radxa Dragon"*) echo "q6a_armbian" ;;
        *"QCS6490"*)      echo "q6a_armbian" ;;
        *"Q6A"*)          echo "q6a_armbian" ;;
        *)                echo "" ;;
    esac
}

if [[ -z "$BOARD" && "$MODE" == "local" ]]; then
    BOARD=$(_detect_board)
fi

# ── Board defaults ────────────────────────────────────────────────────────
_set_board_defaults() {
    case "$BOARD" in
        rpi_hailo)
            [[ -z "$OLLAMA_MODEL" ]] && OLLAMA_MODEL="qwen2.5:1.5b"
            [[ -z "$STACK_DIR"    ]] && STACK_DIR="/home/pi/persona-voice-stack"
            ;;
        q6a_armbian)
            [[ -z "$OLLAMA_MODEL" ]] && OLLAMA_MODEL="qwen2.5:3b"
            [[ -z "$STACK_DIR"    ]] && STACK_DIR="/home/ubuntu/persona-voice-stack"
            ;;
    esac
}

# ── Python / pip check ────────────────────────────────────────────────────
_check_python() {
    for py in python3 python; do
        command -v "$py" &>/dev/null && { PYTHON_CMD="$py"; return; }
    done
    die "Python 3 not found. Install python3."
}

_check_pip() {
    "$PYTHON_CMD" -m pip --version &>/dev/null && return
    warn "pip not found; attempting bootstrap …"
    curl -fsSL https://bootstrap.pypa.io/get-pip.py | "$PYTHON_CMD"
}

# ── Ansible check ─────────────────────────────────────────────────────────
_check_ansible() {
    command -v ansible-playbook &>/dev/null && return
    log "Installing Ansible …"
    "$PYTHON_CMD" -m pip install --user --quiet ansible
    # Add ~/.local/bin to PATH if needed
    export PATH="$HOME/.local/bin:$PATH"
    command -v ansible-playbook &>/dev/null || \
        die "ansible-playbook not found after install. Add ~/.local/bin to PATH."
}

# ── Install persona-installer CLI ─────────────────────────────────────────
_install_cli() {
    if [[ "$SKIP_INSTALL" == "true" ]]; then
        ok "Skipping CLI install (--skip-install)."
        return
    fi
    log "Installing persona-installer CLI …"
    "$PYTHON_CMD" -m pip install --user --quiet -e "${INSTALLER_DIR}"
    export PATH="$HOME/.local/bin:$PATH"
}

# ── Banner ────────────────────────────────────────────────────────────────
echo ""
echo "  $(_cyan 'Persona Shell – AI Device Installer')"
echo "  mode=$(_green "$MODE")  board=$(_green "${BOARD:-?}")  build-image=$(_green "$BUILD_IMAGE")"
echo ""

# ── CONTROL MODE ──────────────────────────────────────────────────────────
if [[ "$MODE" == "control" ]]; then
    log "Running in CONTROL mode (control-machine side)."

    _check_python
    _check_pip
    _install_cli
    _check_ansible

    if [[ "$BUILD_IMAGE" == "true" ]]; then
        # ── Image build sub-mode ───────────────────────────────────────────
        log "Starting image build …"

        # Board selection
        if [[ -z "$BOARD" ]]; then
            if [[ "$NON_INTERACTIVE" == "true" ]]; then
                die "Board required for image build. Use --board=rpi_hailo or --board=q6a_armbian"
            fi
            echo ""
            echo "  Select board:"
            echo "    1) rpi_hailo   – Raspberry Pi 5 + AI HAT+ 2 (Hailo-10H)"
            echo "    2) q6a_armbian – Radxa Dragon Q6A (QCS6490)"
            read -rp "  Choice [1]: " board_choice
            case "${board_choice:-1}" in
                1|rpi_hailo)   BOARD="rpi_hailo" ;;
                2|q6a_armbian) BOARD="q6a_armbian" ;;
                *) die "Invalid board choice." ;;
            esac
        fi

        _set_board_defaults

        case "$BOARD" in
            rpi_hailo)
                BUILD_SCRIPT="${INSTALLER_DIR}/image_build/rpi/build-image.sh"
                ARGS=(
                    "--ollama-model=${OLLAMA_MODEL}"
                    "--whisper-model=${WHISPER_MODEL}"
                    "--piper-voice=${PIPER_VOICE}"
                )
                [[ -n "$IMAGE_PATH"   ]] && ARGS+=("--image=${IMAGE_PATH}")
                [[ -n "$IMAGE_OUTPUT" ]] && ARGS+=("--output=${IMAGE_OUTPUT}")
                [[ -n "$WIFI_SSID"    ]] && ARGS+=("--wifi-ssid=${WIFI_SSID}" "--wifi-password=${WIFI_PASSWORD}")
                [[ "$NON_INTERACTIVE" == "true" ]] && ARGS+=("--non-interactive")
                ;;
            q6a_armbian)
                BUILD_SCRIPT="${INSTALLER_DIR}/image_build/q6a/build-image.sh"
                ARGS=(
                    "--ollama-model=${OLLAMA_MODEL}"
                    "--whisper-model=${WHISPER_MODEL}"
                    "--piper-voice=${PIPER_VOICE}"
                )
                [[ -n "$IMAGE_PATH"   ]] && ARGS+=("--image=${IMAGE_PATH}")
                [[ -n "$IMAGE_OUTPUT" ]] && ARGS+=("--output=${IMAGE_OUTPUT}")
                [[ "$NON_INTERACTIVE" == "true" ]] && ARGS+=("--non-interactive")
                ;;
            *)
                die "Unknown board: $BOARD"
                ;;
        esac

        log "Launching: $BUILD_SCRIPT ${ARGS[*]}"
        exec sudo "$BUILD_SCRIPT" "${ARGS[@]}"

    elif [[ -n "$HOST" ]]; then
        # ── Remote provision sub-mode ──────────────────────────────────────
        log "Provisioning remote device at $HOST …"

        [[ -z "$BOARD" ]] && die "Board required. Use --board=rpi_hailo or --board=q6a_armbian"
        _set_board_defaults

        INV_TMP=$(mktemp /tmp/persona_inv_XXXXXX.ini)
        cat > "$INV_TMP" <<INV
[persona_shell_target]
${HOST} ansible_port=22 ansible_user=$(
    case "$BOARD" in rpi_hailo) echo pi ;; q6a_armbian) echo ubuntu ;; *) echo pi ;; esac
)

[persona_shell_target:vars]
board=${BOARD}
stack_dir=${STACK_DIR}
ollama_model=${OLLAMA_MODEL}
whisper_model=${WHISPER_MODEL}
piper_voice=${PIPER_VOICE}
INV
        trap "rm -f '$INV_TMP'" EXIT

        log "Running ansible-playbook …"
        ansible-playbook \
            "${INSTALLER_DIR}/ansible/site.yml" \
            -i "$INV_TMP" \
            -e "board=${BOARD} stack_dir=${STACK_DIR} ollama_model=${OLLAMA_MODEL} whisper_model=${WHISPER_MODEL} piper_voice=${PIPER_VOICE}" \
            --ask-become-pass

    else
        # ── Interactive CLI ────────────────────────────────────────────────
        log "Launching interactive installer CLI …"
        exec "${PYTHON_CMD}" -m persona_installer
    fi
fi

# ── LOCAL MODE ────────────────────────────────────────────────────────────
if [[ "$MODE" == "local" ]]; then
    log "Running in LOCAL mode (on-device)."

    _check_python
    _check_pip
    _check_ansible

    # Board selection (interactive if not detected/specified)
    if [[ -z "$BOARD" ]]; then
        if [[ "$NON_INTERACTIVE" == "true" ]]; then
            die "Board required. Use --board=rpi_hailo or --board=q6a_armbian"
        fi
        warn "Board not auto-detected from /proc/device-tree/model."
        echo "  1) rpi_hailo   – Raspberry Pi 5 + AI HAT+ 2"
        echo "  2) q6a_armbian – Radxa Dragon Q6A"
        read -rp "  Select board [1]: " board_choice
        case "${board_choice:-1}" in
            1|rpi*) BOARD="rpi_hailo" ;;
            2|q6a*) BOARD="q6a_armbian" ;;
            *) die "Invalid choice." ;;
        esac
    fi

    _set_board_defaults
    ok "Board: $BOARD | Ollama: $OLLAMA_MODEL | Whisper: $WHISPER_MODEL"

    # Write local inventory
    LOCAL_INV="${INSTALLER_DIR}/ansible/inventory_localhost.ini"
    # Update the board/model vars in the localhost inventory
    sed -i "s/^board=.*/board=${BOARD}/" "$LOCAL_INV"
    sed -i "s|^stack_dir=.*|stack_dir=${STACK_DIR}|" "$LOCAL_INV"
    sed -i "s/^ollama_model=.*/ollama_model=${OLLAMA_MODEL}/" "$LOCAL_INV"
    sed -i "s/^whisper_model=.*/whisper_model=${WHISPER_MODEL}/" "$LOCAL_INV"
    sed -i "s/^piper_voice=.*/piper_voice=${PIPER_VOICE}/" "$LOCAL_INV"

    log "Running ansible-playbook locally (Ansible connection=local) …"
    ansible-playbook \
        "${INSTALLER_DIR}/ansible/site.yml" \
        -i "$LOCAL_INV" \
        -e "board=${BOARD} stack_dir=${STACK_DIR} ollama_model=${OLLAMA_MODEL} whisper_model=${WHISPER_MODEL} piper_voice=${PIPER_VOICE}" \
        --become

    ok "Local provisioning complete!"
    echo ""
    echo "  Wyoming connection info for Home Assistant:"
    LOCAL_IP=$(hostname -I | awk '{print $1}')
    echo "    STT  (Faster Whisper): ${LOCAL_IP}:10300"
    echo "    TTS  (Piper):          ${LOCAL_IP}:10200"
    echo "    Wake (openWakeWord):   ${LOCAL_IP}:10400"
    echo "    LLM  (Ollama):         http://${LOCAL_IP}:11434  model=${OLLAMA_MODEL}"
fi

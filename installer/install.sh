#!/usr/bin/env bash
# install.sh – Persona Shell AI Device Installer Bootstrap
#
# Supports two modes:
#
#   CONTROL MODE (default on non-ARM, or --mode=control):
#     1. prepare-boot: writes headless first-boot config to boot media
#        (RPi cloud-init on Trixie, firstrun.sh on Bookworm,
#         or Armbian /root/.not_logged_in_yet)
#     2. wait-for-ssh: polls the device IP until SSH responds
#     3. provision: runs Ansible voice_stack over SSH
#     Skip steps 1–2 by passing --host=IP directly.
#
#   LOCAL MODE (default on ARM device, or --mode=local):
#     Installs Ansible and runs the playbook against localhost.
#     Board auto-detected from /proc/device-tree/model.
#
# Usage:
#   ./install.sh [options]
#
# Options:
#   --mode=control|local          Execution mode (auto-detected if omitted)
#   --board=rpi_hailo|q6a_armbian Board type (auto-detected on the device)
#
#   # Boot media preparation (control mode, without --host):
#   --boot-path=PATH              Mounted boot (RPi) or rootfs (Armbian) path
#   --image=PATH                  .img or .img.xz to customise before flashing
#                                 RPi: losetup -P (root) or mtools. Q6A: losetup (root)
#   --rpi-release=auto|trixie|bookworm
#                                 auto: cloud-init if user-data exists, else firstrun.sh
#                                 trixie: cloud-init NoCloud (current Raspberry Pi OS)
#                                 bookworm: firstrun.sh + userconf.txt
#   --hostname=NAME               Device hostname (default: persona-shell[-q6a])
#   --username=NAME               SSH username (default: board-specific)
#   --password=PASS               Login password
#   --ssh-pubkey=KEY              SSH public key (inline)
#   --wifi-ssid=SSID              Wi-Fi SSID
#   --wifi-password=PASS          Wi-Fi password
#   --wifi-country=CC             Wi-Fi country code (default: DE)
#   --locale=LOCALE               Locale (default: de_DE.UTF-8)
#   --timezone=TZ                 Timezone (default: Europe/Berlin)
#   --wait-host=IP                IP/hostname to poll after boot prep
#   --wait-timeout=SECONDS        SSH wait timeout (default: 300)
#
#   # Provision only (control mode, with --host):
#   --host=IP                     Skip boot prep; provision this device directly
#   --ollama-model=MODEL          Ollama model (default: board-specific)
#   --whisper-model=MODEL         Whisper model (default: tiny-int8)
#   --piper-voice=VOICE           Piper voice (default: de_DE-thorsten-low)
#   --stack-dir=PATH              Voice stack directory on device
#
#   --non-interactive             Fail if required args are missing
#   --skip-install                Skip pip install (assume already installed)
#   --help
#
set -euo pipefail

INSTALLER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ── Defaults ──────────────────────────────────────────────────────────────
MODE=""
BOARD=""
BOOT_PATH=""
IMAGE_PATH=""
RPI_RELEASE="auto"
HOSTNAME_OPT=""
USERNAME_OPT=""
PASSWORD_OPT=""
SSH_PUBKEY_OPT=""
WIFI_SSID=""
WIFI_PASSWORD=""
WIFI_COUNTRY="DE"
LOCALE="de_DE.UTF-8"
TIMEZONE="Europe/Berlin"
WAIT_HOST=""
WAIT_TIMEOUT=300
HOST=""
OLLAMA_MODEL=""
WHISPER_MODEL="tiny-int8"
PIPER_VOICE="de_DE-thorsten-low"
STACK_DIR=""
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
        --mode=*)           MODE="${arg#*=}" ;;
        --board=*)          BOARD="${arg#*=}" ;;
        --boot-path=*)      BOOT_PATH="${arg#*=}" ;;
        --image=*)          IMAGE_PATH="${arg#*=}" ;;
        --rpi-release=*)    RPI_RELEASE="${arg#*=}" ;;
        --hostname=*)       HOSTNAME_OPT="${arg#*=}" ;;
        --username=*)       USERNAME_OPT="${arg#*=}" ;;
        --password=*)       PASSWORD_OPT="${arg#*=}" ;;
        --ssh-pubkey=*)     SSH_PUBKEY_OPT="${arg#*=}" ;;
        --wifi-ssid=*)      WIFI_SSID="${arg#*=}" ;;
        --wifi-password=*)  WIFI_PASSWORD="${arg#*=}" ;;
        --wifi-country=*)   WIFI_COUNTRY="${arg#*=}" ;;
        --locale=*)         LOCALE="${arg#*=}" ;;
        --timezone=*)       TIMEZONE="${arg#*=}" ;;
        --wait-host=*)      WAIT_HOST="${arg#*=}" ;;
        --wait-timeout=*)   WAIT_TIMEOUT="${arg#*=}" ;;
        --host=*)           HOST="${arg#*=}" ;;
        --ollama-model=*)   OLLAMA_MODEL="${arg#*=}" ;;
        --whisper-model=*)  WHISPER_MODEL="${arg#*=}" ;;
        --piper-voice=*)    PIPER_VOICE="${arg#*=}" ;;
        --stack-dir=*)      STACK_DIR="${arg#*=}" ;;
        --non-interactive)  NON_INTERACTIVE=true ;;
        --skip-install)     SKIP_INSTALL=true ;;
        --help|-h)
            grep '^#' "$0" | sed 's/^# \?//'
            exit 0 ;;
        *) die "Unknown option: $arg" ;;
    esac
done

case "$RPI_RELEASE" in
    auto|trixie|bookworm) ;;
    *) die "Ungültiges --rpi-release / invalid release: $RPI_RELEASE (auto|trixie|bookworm)" ;;
esac

# ── Mode / board auto-detection ───────────────────────────────────────────
_detect_mode() {
    case "$(uname -m)" in aarch64|arm*) echo "local" ;; *) echo "control" ;; esac
}

_detect_board() {
    local model=""
    [[ -f /proc/device-tree/model ]] && model=$(cat /proc/device-tree/model | tr -d '\0')
    case "$model" in
        *"Raspberry Pi"*) echo "rpi_hailo" ;;
        *"Radxa Dragon"*|*"QCS6490"*|*"Q6A"*) echo "q6a_armbian" ;;
        *) echo "" ;;
    esac
}

[[ -z "$MODE" ]] && MODE=$(_detect_mode)
[[ -z "$BOARD" && "$MODE" == "local" ]] && BOARD=$(_detect_board)

# ── Board defaults ────────────────────────────────────────────────────────
_set_board_defaults() {
    case "$BOARD" in
        rpi_hailo)
            [[ -z "$OLLAMA_MODEL" ]] && OLLAMA_MODEL="qwen2.5:1.5b"
            [[ -z "$STACK_DIR"    ]] && STACK_DIR="/home/pi/persona-voice-stack"
            [[ -z "$USERNAME_OPT" ]] && USERNAME_OPT="pi"
            [[ -z "$HOSTNAME_OPT" ]] && HOSTNAME_OPT="persona-shell"
            ;;
        q6a_armbian)
            [[ -z "$OLLAMA_MODEL" ]] && OLLAMA_MODEL="qwen2.5:3b"
            [[ -z "$STACK_DIR"    ]] && STACK_DIR="/home/ubuntu/persona-voice-stack"
            [[ -z "$USERNAME_OPT" ]] && USERNAME_OPT="ubuntu"
            [[ -z "$HOSTNAME_OPT" ]] && HOSTNAME_OPT="persona-shell-q6a"
            ;;
    esac
}

# ── Tooling checks ────────────────────────────────────────────────────────
_check_python() {
    for py in python3 python; do
        command -v "$py" &>/dev/null && { PYTHON_CMD="$py"; return; }
    done
    die "Python 3 not found."
}

_check_pip() {
    "$PYTHON_CMD" -m pip --version &>/dev/null && return
    warn "pip not found; bootstrapping …"
    curl -fsSL https://bootstrap.pypa.io/get-pip.py | "$PYTHON_CMD"
}

_check_ansible() {
    command -v ansible-playbook &>/dev/null && return
    log "Installing Ansible …"
    "$PYTHON_CMD" -m pip install --user --quiet ansible
    export PATH="$HOME/.local/bin:$PATH"
    command -v ansible-playbook &>/dev/null || \
        die "ansible-playbook not found after install. Add ~/.local/bin to PATH."
}

_install_cli() {
    [[ "$SKIP_INSTALL" == "true" ]] && { ok "Skipping CLI install."; return; }
    log "Installing persona-installer CLI …"
    "$PYTHON_CMD" -m pip install --user --quiet -e "${INSTALLER_DIR}"
    export PATH="$HOME/.local/bin:$PATH"
}

# ── SSH availability wait ─────────────────────────────────────────────────
_wait_for_ssh() {
    local host="$1" timeout="$2" elapsed=0 interval=10
    log "Warte auf SSH auf $host (Timeout ${timeout}s) / Waiting for SSH on $host …"
    while (( elapsed < timeout )); do
        if nc -z -w 3 "$host" 22 2>/dev/null; then
            ok "SSH auf / on $host erreichbar / reachable."
            return 0
        fi
        sleep "$interval"
        (( elapsed += interval ))
        log "  ${elapsed}s / ${timeout}s …"
    done
    die "SSH auf / on $host nicht erreichbar nach / not reachable after ${timeout}s."
}

# ── Ansible provision ─────────────────────────────────────────────────────
_run_ansible() {
    local target_host="$1"
    local inv_file; inv_file=$(mktemp /tmp/persona_inv_XXXXXX.ini)
    trap "rm -f '$inv_file'" RETURN

    cat > "$inv_file" <<INV
[persona_shell_target]
${target_host} ansible_port=22 ansible_user=${USERNAME_OPT}

[persona_shell_target:vars]
board=${BOARD}
stack_dir=${STACK_DIR}
ollama_model=${OLLAMA_MODEL}
whisper_model=${WHISPER_MODEL}
piper_voice=${PIPER_VOICE}
INV
    if [[ -n "$PASSWORD_OPT" ]]; then
        echo "ansible_ssh_pass=${PASSWORD_OPT}" >> "$inv_file"
    fi
    if [[ -n "$SSH_PUBKEY_OPT" ]]; then
        # pubkey already installed on device; use key-based auth
        :
    fi

    log "Starte Ansible-Provisionierung / Running Ansible provisioning …"
    ansible-playbook \
        "${INSTALLER_DIR}/ansible/site.yml" \
        -i "$inv_file" \
        -e "board=${BOARD} stack_dir=${STACK_DIR} ollama_model=${OLLAMA_MODEL} \
            whisper_model=${WHISPER_MODEL} piper_voice=${PIPER_VOICE}" \
        --ask-become-pass
}

# ── Boot prep (non-interactive wrapper) ───────────────────────────────────
_run_boot_prep() {
    local bp_args=(
        "--board=${BOARD}"
        "--hostname=${HOSTNAME_OPT}"
        "--username=${USERNAME_OPT}"
        "--locale=${LOCALE}"
        "--timezone=${TIMEZONE}"
        "--wifi-country=${WIFI_COUNTRY}"
        "--non-interactive"
    )
    [[ -n "$BOOT_PATH"     ]] && bp_args+=("--boot-path=${BOOT_PATH}")
    [[ -n "$IMAGE_PATH"    ]] && bp_args+=("--image=${IMAGE_PATH}")
    [[ "$BOARD" == "rpi_hailo" ]] && bp_args+=("--rpi-release=${RPI_RELEASE}")
    [[ -n "$PASSWORD_OPT"  ]] && bp_args+=("--password=${PASSWORD_OPT}")
    [[ -n "$SSH_PUBKEY_OPT" ]] && bp_args+=("--ssh-pubkey=${SSH_PUBKEY_OPT}")
    [[ -n "$WIFI_SSID"     ]] && bp_args+=("--wifi-ssid=${WIFI_SSID}" "--wifi-password=${WIFI_PASSWORD}")

    log "Boot-Medium vorbereiten / Preparing boot media …"
    "$PYTHON_CMD" -m persona_installer prepare-boot "${bp_args[@]}"
}

# ── Banner ────────────────────────────────────────────────────────────────
echo ""
echo "  $(_cyan 'Persona Shell – AI Device Installer')"
echo "  mode=$(_green "$MODE")  board=$(_green "${BOARD:-?}")"
echo ""

# ── CONTROL MODE ──────────────────────────────────────────────────────────
if [[ "$MODE" == "control" ]]; then
    log "Ausführung auf Steuerungsrechner / Running in CONTROL mode."

    _check_python
    _check_pip
    _install_cli
    _check_ansible

    if [[ -n "$HOST" ]]; then
        # ── Provision-only sub-mode (device already reachable) ─────────────
        [[ -z "$BOARD" ]] && die "--board required. Use --board=rpi_hailo or --board=q6a_armbian"
        _set_board_defaults
        ok "Gerät direkt provisionieren / Provisioning device at $HOST"
        _run_ansible "$HOST"
    else
        # ── Boot-prep + wait + provision flow ─────────────────────────────
        # Board selection
        if [[ -z "$BOARD" ]]; then
            if [[ "$NON_INTERACTIVE" == "true" ]]; then
                die "--board required in --non-interactive mode."
            fi
            echo "  Ziel-Board / Target board:"
            echo "    1) rpi_hailo   – Raspberry Pi 5 + AI HAT+ 2 (Hailo-10H)"
            echo "    2) q6a_armbian – Radxa Dragon Q6A (QCS6490)"
            read -rp "  Auswahl / Choice [1]: " board_choice
            case "${board_choice:-1}" in
                1|rpi*) BOARD="rpi_hailo" ;;
                2|q6a*) BOARD="q6a_armbian" ;;
                *) die "Ungültige Auswahl / Invalid choice." ;;
            esac
        fi

        _set_board_defaults

        # Interactive prompts for missing values
        if [[ "$NON_INTERACTIVE" == "false" ]]; then
            [[ -z "$PASSWORD_OPT" && -z "$SSH_PUBKEY_OPT" ]] && \
                PASSWORD_OPT=$(ask "Passwort / Password for ${USERNAME_OPT}" "")
            if [[ -z "$WAIT_HOST" ]]; then
                WAIT_HOST=$(ask "IP-Adresse des Geräts nach dem Start / Device IP after boot" "")
            fi
            if [[ -z "$BOOT_PATH" && -z "$IMAGE_PATH" ]]; then
                echo ""
                echo "  Boot-Medium vorbereiten:"
                if [[ "$BOARD" == "rpi_hailo" ]]; then
                    echo "  Trixie (aktuell): cloud-init. Bookworm: firstrun.sh."
                    echo "  auto wählt cloud-init, wenn user-data auf der Boot-Partition liegt."
                    echo "  Pfad zur eingebundenen Boot-Partition, oder eine .img / .img.xz."
                    echo "  Image: root nutzt losetup -P, sonst mtools (mcopy)."
                    IMG_OR_MOUNT=$(ask "Boot-Pfad oder .img[.xz] / boot path or image" "/mnt/rpi-boot")
                    case "$IMG_OR_MOUNT" in
                        *.img|*.img.xz|*.xz) IMAGE_PATH="$IMG_OR_MOUNT" ;;
                        *) BOOT_PATH="$IMG_OR_MOUNT" ;;
                    esac
                    REL=$(ask "Release auto|trixie|bookworm" "auto")
                    case "$REL" in
                        auto|trixie|bookworm) RPI_RELEASE="$REL" ;;
                        *) die "Ungültiges --rpi-release / invalid release: $REL" ;;
                    esac
                else
                    echo "  Pfad zur eingebundenen rootfs-Partition (oder .img-Datei)."
                    IMG_OR_MOUNT=$(ask "Rootfs-Pfad oder .img / rootfs path or .img" "")
                    if [[ "$IMG_OR_MOUNT" == *.img ]]; then
                        IMAGE_PATH="$IMG_OR_MOUNT"
                    else
                        BOOT_PATH="$IMG_OR_MOUNT"
                    fi
                fi
            fi
        fi

        # Validate
        [[ -z "$PASSWORD_OPT" && -z "$SSH_PUBKEY_OPT" ]] && \
            die "Passwort oder SSH-Key erforderlich / Password or SSH key required."
        [[ -z "$BOOT_PATH" && -z "$IMAGE_PATH" ]] && \
            die "Boot-Pfad oder Image-Pfad erforderlich / boot-path or image required."

        # Step 1: Boot media preparation
        _run_boot_prep

        # Step 2: Eject / flash instruction
        echo ""
        ok "Boot-Medium vorbereitet / Boot media prepared."
        if [[ "$BOARD" == "rpi_hailo" ]]; then
            if [[ -n "$IMAGE_PATH" ]]; then
                echo "  Image mit Raspberry Pi Imager flashen („Use custom“), dann starten."
                echo "  Flash the prepared image with Raspberry Pi Imager (Use custom), then power on."
            else
                echo "  SD-Karte sicher auswerfen und in den Pi einsetzen, dann starten."
                echo "  Safely eject the SD card, insert into Pi, power on."
            fi
            echo "  Erster Start: cloud-init (Trixie) oder firstrun.sh (Bookworm)."
        else
            echo "  Image mit Armbian Imager im EDL-Modus auf den Q6A flashen, dann starten."
            echo "  Flash the image with Armbian Imager (EDL mode) onto Q6A, power on."
        fi
        echo ""

        # Step 3: Wait for SSH
        if [[ -n "$WAIT_HOST" ]]; then
            if [[ "$NON_INTERACTIVE" == "false" ]]; then
                read -rp "  Enter drücken, wenn das Gerät startet / Press Enter when device is booting: " _
            fi
            _wait_for_ssh "$WAIT_HOST" "$WAIT_TIMEOUT"
            TARGET_HOST="$WAIT_HOST"
        else
            if [[ "$NON_INTERACTIVE" == "false" ]]; then
                read -rp "  Warte auf Start, dann IP eingeben / Wait for boot, then enter device IP: " TARGET_HOST
            else
                die "--wait-host required in --non-interactive mode."
            fi
        fi

        # Step 4: Provision via Ansible
        _run_ansible "$TARGET_HOST"
    fi

    ok "Fertig / Done!"
fi

# ── LOCAL MODE ────────────────────────────────────────────────────────────
if [[ "$MODE" == "local" ]]; then
    log "Ausführung auf dem Gerät / Running in LOCAL mode."

    _check_python
    _check_pip
    _check_ansible

    if [[ -z "$BOARD" ]]; then
        if [[ "$NON_INTERACTIVE" == "true" ]]; then
            die "--board required. Use --board=rpi_hailo or --board=q6a_armbian"
        fi
        warn "Board nicht automatisch erkannt / Board not auto-detected."
        echo "  1) rpi_hailo   – Raspberry Pi 5 + AI HAT+ 2"
        echo "  2) q6a_armbian – Radxa Dragon Q6A"
        read -rp "  Auswahl / Select board [1]: " board_choice
        case "${board_choice:-1}" in
            1|rpi*) BOARD="rpi_hailo" ;;
            2|q6a*) BOARD="q6a_armbian" ;;
            *) die "Invalid choice." ;;
        esac
    fi

    _set_board_defaults
    ok "Board: $BOARD | Ollama: $OLLAMA_MODEL | Whisper: $WHISPER_MODEL"

    # Update localhost inventory
    LOCAL_INV="${INSTALLER_DIR}/ansible/inventory_localhost.ini"
    sed -i "s/^board=.*/board=${BOARD}/" "$LOCAL_INV"
    sed -i "s|^stack_dir=.*|stack_dir=${STACK_DIR}|" "$LOCAL_INV"
    sed -i "s/^ollama_model=.*/ollama_model=${OLLAMA_MODEL}/" "$LOCAL_INV"
    sed -i "s/^whisper_model=.*/whisper_model=${WHISPER_MODEL}/" "$LOCAL_INV"
    sed -i "s/^piper_voice=.*/piper_voice=${PIPER_VOICE}/" "$LOCAL_INV"

    log "Starte Ansible lokal / Running Ansible locally …"
    ansible-playbook \
        "${INSTALLER_DIR}/ansible/site.yml" \
        -i "$LOCAL_INV" \
        -e "board=${BOARD} stack_dir=${STACK_DIR} ollama_model=${OLLAMA_MODEL} \
            whisper_model=${WHISPER_MODEL} piper_voice=${PIPER_VOICE}" \
        --become

    ok "Lokale Einrichtung abgeschlossen / Local provisioning complete!"
    LOCAL_IP=$(hostname -I | awk '{print $1}')
    echo ""
    echo "  Wyoming-Verbindungsinfos für Home Assistant / Wyoming info for HA:"
    echo "    STT  (Faster Whisper): ${LOCAL_IP}:10300"
    echo "    TTS  (Piper):          ${LOCAL_IP}:10200"
    echo "    Wake (openWakeWord):   ${LOCAL_IP}:10400"
    echo "    LLM  (Ollama):         http://${LOCAL_IP}:11434  model=${OLLAMA_MODEL}"
fi

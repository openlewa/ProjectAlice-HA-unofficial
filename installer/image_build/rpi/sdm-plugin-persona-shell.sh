#!/bin/bash
# sdm plugin: persona-shell
# Installs the Persona Shell AI voice stack into a Raspberry Pi OS image.
#
# Usage (via sdm):
#   sdm --customize /path/to/image.img \
#       --plugin /path/to/sdm-plugin-persona-shell.sh:"$(cat config.env)"
#
# Plugin options (pipe-separated key=value, passed as the second argument):
#   ollama_model=qwen2.5:1.5b
#   whisper_model=tiny-int8
#   piper_voice=de_DE-thorsten-low
#   install_hailo=true
#   install_hailo_ollama=true
#   stack_dir=/home/pi/persona-voice-stack
#
# sdm plugin interface:
#   Phase 0: runs on the host OS, before the chroot is entered.
#   Phase 1: runs inside the chroot (can apt-get, pip install, etc.).
#   post-install: runs after phase 1, still inside the chroot.
#
# sdm documentation: https://github.com/gitbls/sdm

PLUGIN_NAME="persona-shell"
PLUGIN_VERSION="0.2.0"

# ── Parse plugin options ─────────────────────────────────────────────────
# sdm passes options as "key=val|key2=val2" in $2.
# We parse them into local variables.

_parse_opts() {
    local opts="${1:-}"
    ollama_model="qwen2.5:1.5b"
    whisper_model="tiny-int8"
    piper_voice="de_DE-thorsten-low"
    install_hailo="true"
    install_hailo_ollama="true"
    stack_dir="/home/pi/persona-voice-stack"
    wifi_ssid=""
    wifi_password=""
    hostname="persona-shell"

    IFS='|' read -ra pairs <<< "$opts"
    for pair in "${pairs[@]}"; do
        key="${pair%%=*}"
        val="${pair#*=}"
        case "$key" in
            ollama_model)       ollama_model="$val" ;;
            whisper_model)      whisper_model="$val" ;;
            piper_voice)        piper_voice="$val" ;;
            install_hailo)      install_hailo="$val" ;;
            install_hailo_ollama) install_hailo_ollama="$val" ;;
            stack_dir)          stack_dir="$val" ;;
            wifi_ssid)          wifi_ssid="$val" ;;
            wifi_password)      wifi_password="$val" ;;
            hostname)           hostname="$val" ;;
        esac
    done
}

# ── Main plugin function ──────────────────────────────────────────────────
# sdm calls: source this_file; then calls do_persona-shell "$phase" "$opts"
# (Function name must match the plugin name with dashes replaced by underscores
# in some sdm versions; we also define the hyphenated form.)

function do_persona_shell() {
    local phase="$1"
    local opts="$2"
    _parse_opts "$opts"

    case "$phase" in
        # ── Phase 0: host side (outside chroot) ────────────────────────
        "0")
            echo "[$PLUGIN_NAME v$PLUGIN_VERSION] Phase 0: copying config files"

            # Write the voice stack config to the image (via $IMG_ROOT if set,
            # otherwise $SDMPT which sdm sets to the image mount point)
            local img_root="${SDMPT:-${IMG_ROOT:-}}"
            if [[ -n "$img_root" && -d "$img_root" ]]; then
                mkdir -p "${img_root}${stack_dir}"
                _write_config_env "${img_root}/etc/persona-shell.env"
                _write_firstboot_script "${img_root}/etc/persona-shell-firstboot.sh"
                echo "[$PLUGIN_NAME] Config written to image."
            else
                echo "[$PLUGIN_NAME] WARNING: Image mount point not found; config files will be created in phase 1."
            fi
            ;;

        # ── Phase 1: inside chroot ──────────────────────────────────────
        "1")
            echo "[$PLUGIN_NAME v$PLUGIN_VERSION] Phase 1: installing packages"

            # Ensure config exists (fallback if phase 0 had no mount point)
            [[ -f /etc/persona-shell.env ]] || _write_config_env /etc/persona-shell.env
            [[ -f /etc/persona-shell-firstboot.sh ]] || _write_firstboot_script /etc/persona-shell-firstboot.sh

            # Hostname
            echo "$hostname" > /etc/hostname
            sed -i "s/127.0.1.1.*/127.0.1.1\t$hostname/" /etc/hosts 2>/dev/null || \
                echo "127.0.1.1  $hostname" >> /etc/hosts

            # Base packages
            apt-get update -qq
            apt-get install -y --no-install-recommends \
                git curl wget ca-certificates gnupg lsb-release \
                python3 python3-pip jq

            # Docker
            if ! command -v docker &>/dev/null; then
                curl -fsSL https://get.docker.com | sh || true
            fi
            usermod -aG docker pi || true

            # Hailo-10H base stack
            if [[ "$install_hailo" == "true" ]]; then
                apt-get install -y hailo-all || \
                    echo "[$PLUGIN_NAME] WARNING: hailo-all install failed; install manually after first boot."
            fi

            # hailo-ollama (Hailo LLM backend, same API as Ollama)
            if [[ "$install_hailo_ollama" == "true" ]]; then
                pip3 install --break-system-packages hailo-ollama 2>/dev/null || \
                pip3 install hailo-ollama 2>/dev/null || \
                    echo "[$PLUGIN_NAME] hailo-ollama not in pip; falling back to standard Ollama."
            fi

            # Standard Ollama (fallback if hailo-ollama failed)
            if ! command -v ollama &>/dev/null && ! pip3 show hailo-ollama &>/dev/null 2>&1; then
                curl -fsSL https://ollama.com/install.sh | sh || true
            fi

            # Stack directory
            mkdir -p "$stack_dir"
            chown -R pi:pi "$stack_dir" 2>/dev/null || true

            # Wyoming Docker Compose
            _write_docker_compose > "${stack_dir}/docker-compose.yml"

            # GPU memory (headless)
            grep -q "^gpu_mem=" /boot/config.txt 2>/dev/null && \
                sed -i 's/^gpu_mem=.*/gpu_mem=16/' /boot/config.txt || \
                echo "gpu_mem=16" >> /boot/config.txt

            # First-boot systemd service
            _install_firstboot_service
            ;;

        # ── post-install: still inside chroot ──────────────────────────
        "post-install")
            echo "[$PLUGIN_NAME v$PLUGIN_VERSION] post-install: enabling services"
            systemctl enable persona-shell-firstboot.service 2>/dev/null || true
            systemctl enable docker 2>/dev/null || true
            ;;

        *)
            echo "[$PLUGIN_NAME] Unknown phase: $phase"
            ;;
    esac
}

# Hyphenated alias (some sdm versions require this)
function "do_persona-shell"() { do_persona_shell "$@"; }

# ── Helper functions ──────────────────────────────────────────────────────

_write_config_env() {
    cat > "$1" <<EOF
# Persona Shell AI Voice Stack – Runtime Configuration
# Generated by sdm-plugin-persona-shell.sh
PERSONA_SHELL_BOARD=rpi_hailo
PERSONA_SHELL_OLLAMA_MODEL=${ollama_model}
PERSONA_SHELL_WHISPER_MODEL=${whisper_model}
PERSONA_SHELL_PIPER_VOICE=${piper_voice}
PERSONA_SHELL_STACK_DIR=${stack_dir}
EOF
}

_write_firstboot_script() {
    cat > "$1" <<'SCRIPT'
#!/bin/bash
# Persona Shell – first-boot provisioning
# Runs once on the first boot to pull models and Docker images.
set -euo pipefail

source /etc/persona-shell.env

log() { echo "[persona-shell first-boot] $*"; }

log "Starting first-boot setup..."

# Pull Ollama model (download happens here, not baked into image)
if command -v ollama &>/dev/null; then
    systemctl start ollama || true
    sleep 5
    log "Pulling Ollama model: $PERSONA_SHELL_OLLAMA_MODEL"
    ollama pull "$PERSONA_SHELL_OLLAMA_MODEL" || log "WARNING: ollama pull failed; retry manually."
elif command -v hailo-ollama &>/dev/null; then
    hailo-ollama pull "$PERSONA_SHELL_OLLAMA_MODEL" || log "WARNING: hailo-ollama pull failed."
fi

# Pull Wyoming Docker images
if command -v docker &>/dev/null; then
    cd "$PERSONA_SHELL_STACK_DIR"
    log "Starting Wyoming services (docker compose up)..."
    docker compose pull || log "WARNING: docker compose pull failed."
    docker compose up -d || log "WARNING: docker compose up failed."
fi

# Disable this service after first run
systemctl disable persona-shell-firstboot.service || true
log "First-boot setup complete."
SCRIPT
    chmod +x "$1"
}

_write_docker_compose() {
    cat <<EOF
# Persona Shell – Wyoming Voice Stack
# Board: rpi_hailo (Raspberry Pi 5 + AI HAT+ 2)
services:
  whisper:
    image: rhasspy/wyoming-faster-whisper
    restart: unless-stopped
    ports: ["10300:10300"]
    volumes: ["./whisper-data:/data"]
    command: >
      --model ${whisper_model}
      --language de
      --uri tcp://0.0.0.0:10300
  piper:
    image: rhasspy/wyoming-piper
    restart: unless-stopped
    ports: ["10200:10200"]
    volumes: ["./piper-data:/data"]
    command: >
      --voice ${piper_voice}
      --uri tcp://0.0.0.0:10200
  openwakeword:
    image: rhasspy/wyoming-openwakeword
    restart: unless-stopped
    ports: ["10400:10400"]
    volumes: ["./oww-data:/data"]
    command: --uri tcp://0.0.0.0:10400 --preload-model ok_nabu
EOF
}

_install_firstboot_service() {
    cat > /etc/systemd/system/persona-shell-firstboot.service <<EOF
[Unit]
Description=Persona Shell First-Boot Setup
After=network-online.target docker.service
Wants=network-online.target
ConditionPathExists=/etc/persona-shell-firstboot.sh

[Service]
Type=oneshot
ExecStart=/etc/persona-shell-firstboot.sh
RemainAfterExit=yes
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF
}

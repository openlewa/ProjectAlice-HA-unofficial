#!/bin/bash
# customize-image.sh – Chroot-based customization of an Armbian image for Q6A
#
# This script mounts an Armbian ARM64 image (specifically the UFS-flashable
# variant for the Radxa Dragon Q6A), runs customization inside a chroot, and
# produces a modified image.
#
# Note on Q6A image format:
#   The Q6A boots from internal UFS flash, not an SD card.  Armbian for Q6A
#   ships a UFS image file (filename contains "-ufs").  The image is flashed
#   via Armbian Imager + Qualcomm EDL mode (see build-image.sh for details).
#   This script customizes the root partition of that image.
#
# Usage:
#   sudo ./customize-image.sh [options]
#
# Options:
#   --image PATH          Armbian image (must be a -ufs .img file)
#   --output PATH         Output image path (default: persona-shell-q6a.img)
#   --hostname NAME       (default: persona-shell-q6a)
#   --ollama-model MODEL  (default: qwen2.5:3b)
#   --whisper-model MODEL (default: base-int8)
#   --piper-voice VOICE   (default: de_DE-thorsten-low)
#   --install-qairt       Install QAIRT NPU runtime (optional, adds setup time)
#   --non-interactive
#   --help
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ── Defaults ──────────────────────────────────────────────────────────────
IMAGE=""
OUTPUT="persona-shell-q6a.img"
HOSTNAME="persona-shell-q6a"
OLLAMA_MODEL="qwen2.5:3b"
WHISPER_MODEL="base-int8"
PIPER_VOICE="de_DE-thorsten-low"
INSTALL_QAIRT="false"
NON_INTERACTIVE=false
MOUNT_DIR=""

# ── Argument parsing ──────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
    case "$1" in
        --image)          IMAGE="$2"; shift 2 ;;
        --output)         OUTPUT="$2"; shift 2 ;;
        --hostname)       HOSTNAME="$2"; shift 2 ;;
        --ollama-model)   OLLAMA_MODEL="$2"; shift 2 ;;
        --whisper-model)  WHISPER_MODEL="$2"; shift 2 ;;
        --piper-voice)    PIPER_VOICE="$2"; shift 2 ;;
        --install-qairt)  INSTALL_QAIRT="true"; shift ;;
        --non-interactive) NON_INTERACTIVE=true; shift ;;
        --help|-h)
            grep '^#' "$0" | sed 's/^# \?//'
            exit 0 ;;
        *) echo "Unknown option: $1" >&2; exit 1 ;;
    esac
done

log()    { echo "[persona-shell Q6A] $*"; }
die()    { echo "[persona-shell Q6A] ERROR: $*" >&2; exit 1; }
ask()    { local prompt="$1" default="$2" answer; \
           read -rp "$prompt [$default]: " answer; echo "${answer:-$default}"; }

cleanup() {
    log "Cleaning up mounts …"
    for bind in /dev/pts /dev /proc /sys; do
        umount "${MOUNT_DIR}${bind}" 2>/dev/null || true
    done
    umount "$MOUNT_DIR" 2>/dev/null || true
    [[ -n "${LOOP_DEV:-}" ]] && losetup -d "$LOOP_DEV" 2>/dev/null || true
    [[ -n "$MOUNT_DIR" ]] && rmdir "$MOUNT_DIR" 2>/dev/null || true
}
trap cleanup EXIT

# ── Pre-flight checks ─────────────────────────────────────────────────────
[[ $EUID -ne 0 ]] && die "Must run as root."

for cmd in losetup mount chroot qemu-aarch64-static; do
    command -v "$cmd" &>/dev/null || \
        die "$cmd not found. Install: apt install qemu-user-static binfmt-support"
done

# ── Interactive prompts ───────────────────────────────────────────────────
if [[ -z "$IMAGE" && "$NON_INTERACTIVE" == "false" ]]; then
    echo "=== Persona Shell – Armbian Q6A Image Customizer ==="
    echo ""
    IMAGE=$(ask "Path to Armbian Q6A image (must be -ufs .img)" "")
    [[ -z "$IMAGE" ]] && die "No image path."
    OUTPUT=$(ask "Output image path" "$OUTPUT")
    HOSTNAME=$(ask "Target hostname" "$HOSTNAME")
    OLLAMA_MODEL=$(ask "Ollama model" "$OLLAMA_MODEL")
    WHISPER_MODEL=$(ask "Whisper model (base-int8 / tiny-int8)" "$WHISPER_MODEL")
    INSTALL_QAIRT=$(ask "Install QAIRT NPU runtime? [true/false]" "$INSTALL_QAIRT")
fi

[[ -z "$IMAGE" ]] && die "No image path. Use --image."
[[ ! -f "$IMAGE" ]] && die "Image not found: $IMAGE"
[[ "$IMAGE" != *ufs* ]] && log "WARNING: image filename does not contain 'ufs'; verify it is the UFS variant."

# ── Copy image ────────────────────────────────────────────────────────────
[[ "$IMAGE" != "$OUTPUT" ]] && { log "Copying image …"; cp "$IMAGE" "$OUTPUT"; }

# ── Mount image ───────────────────────────────────────────────────────────
log "Setting up loop device …"
LOOP_DEV=$(losetup --find --show --partscan "$OUTPUT")
log "Loop device: $LOOP_DEV"

# Find root partition (usually the largest, partition 2 on typical Armbian)
ROOT_PART="${LOOP_DEV}p2"
[[ -b "${LOOP_DEV}p2" ]] || ROOT_PART="${LOOP_DEV}p1"
[[ -b "$ROOT_PART" ]] || die "Cannot find root partition on $LOOP_DEV"

MOUNT_DIR=$(mktemp -d)
log "Mounting ${ROOT_PART} → ${MOUNT_DIR}"
mount "$ROOT_PART" "$MOUNT_DIR"

# ── Bind mounts for chroot ────────────────────────────────────────────────
for bind in /proc /sys /dev /dev/pts; do
    mount --bind "$bind" "${MOUNT_DIR}${bind}"
done

# QEMU for AArch64 chroot on x86_64 host
cp /usr/bin/qemu-aarch64-static "${MOUNT_DIR}/usr/bin/" 2>/dev/null || true

# ── Customization script (runs inside chroot) ─────────────────────────────
log "Running customization inside chroot …"
chroot "$MOUNT_DIR" /bin/bash -c "
set -euo pipefail

HOSTNAME='${HOSTNAME}'
STACK_DIR='/home/ubuntu/persona-voice-stack'
OLLAMA_MODEL='${OLLAMA_MODEL}'
WHISPER_MODEL='${WHISPER_MODEL}'
PIPER_VOICE='${PIPER_VOICE}'
INSTALL_QAIRT='${INSTALL_QAIRT}'

echo '[chroot] Setting hostname ...'
echo \"\$HOSTNAME\" > /etc/hostname
sed -i 's/127.0.1.1.*/127.0.1.1  '\"\$HOSTNAME\"'/' /etc/hosts 2>/dev/null || \
    echo '127.0.1.1  '\"\$HOSTNAME\" >> /etc/hosts

echo '[chroot] Updating apt ...'
apt-get update -qq

echo '[chroot] Installing base packages ...'
apt-get install -y --no-install-recommends \
    git curl wget ca-certificates gnupg lsb-release \
    python3 python3-pip jq \
    mesa-vulkan-drivers vulkan-tools libvulkan1

echo '[chroot] Installing Docker ...'
if ! command -v docker &>/dev/null; then
    # Install from Docker apt repo (AArch64 Armbian/Ubuntu)
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg | \
        gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    chmod a+r /etc/apt/keyrings/docker.gpg
    ARCH=\$(dpkg --print-architecture)
    CODENAME=\$(. /etc/os-release && echo \"\$VERSION_CODENAME\")
    echo \"deb [arch=\$ARCH signed-by=/etc/apt/keyrings/docker.gpg] \
        https://download.docker.com/linux/ubuntu \$CODENAME stable\" > \
        /etc/apt/sources.list.d/docker.list
    apt-get update -qq
    apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
fi
usermod -aG docker ubuntu || true
systemctl enable docker 2>/dev/null || true

echo '[chroot] Installing Ollama ...'
if ! command -v ollama &>/dev/null; then
    curl -fsSL https://ollama.com/install.sh | sh || true
fi
systemctl enable ollama 2>/dev/null || true

echo '[chroot] Creating stack directory ...'
mkdir -p \"\$STACK_DIR\"/{whisper-data,piper-data,oww-data}
chown -R ubuntu:ubuntu \"\$STACK_DIR\" 2>/dev/null || true

echo '[chroot] Writing docker-compose.yml ...'
cat > \"\$STACK_DIR/docker-compose.yml\" <<'COMPOSE'
services:
  whisper:
    image: rhasspy/wyoming-faster-whisper
    restart: unless-stopped
    ports: [\"10300:10300\"]
    volumes: [\"./whisper-data:/data\"]
    command: --model ${WHISPER_MODEL} --language de --uri tcp://0.0.0.0:10300
  piper:
    image: rhasspy/wyoming-piper
    restart: unless-stopped
    ports: [\"10200:10200\"]
    volumes: [\"./piper-data:/data\"]
    command: --voice ${PIPER_VOICE} --uri tcp://0.0.0.0:10200
  openwakeword:
    image: rhasspy/wyoming-openwakeword
    restart: unless-stopped
    ports: [\"10400:10400\"]
    volumes: [\"./oww-data:/data\"]
    command: --uri tcp://0.0.0.0:10400 --preload-model ok_nabu
COMPOSE

echo '[chroot] Writing /etc/persona-shell.env ...'
cat > /etc/persona-shell.env <<ENV
PERSONA_SHELL_BOARD=q6a_armbian
PERSONA_SHELL_OLLAMA_MODEL=\$OLLAMA_MODEL
PERSONA_SHELL_WHISPER_MODEL=\$WHISPER_MODEL
PERSONA_SHELL_PIPER_VOICE=\$PIPER_VOICE
PERSONA_SHELL_STACK_DIR=\$STACK_DIR
ENV

echo '[chroot] Writing first-boot service ...'
cat > /etc/persona-shell-firstboot.sh <<'FIRSTBOOT'
#!/bin/bash
set -euo pipefail
source /etc/persona-shell.env
log() { echo \"[persona-shell first-boot] \$*\"; }
log 'Starting first-boot setup ...'
systemctl start ollama || true; sleep 5
ollama pull \"\$PERSONA_SHELL_OLLAMA_MODEL\" || log 'WARNING: ollama pull failed.'
cd \"\$PERSONA_SHELL_STACK_DIR\"
docker compose pull || log 'WARNING: docker compose pull failed.'
docker compose up -d || log 'WARNING: docker compose up failed.'
systemctl disable persona-shell-firstboot.service || true
log 'First-boot complete.'
FIRSTBOOT
chmod +x /etc/persona-shell-firstboot.sh

cat > /etc/systemd/system/persona-shell-firstboot.service <<SVC
[Unit]
Description=Persona Shell First-Boot Setup
After=network-online.target docker.service ollama.service
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/etc/persona-shell-firstboot.sh
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
SVC
systemctl enable persona-shell-firstboot.service 2>/dev/null || true

echo '[chroot] Done.'
"

log "Chroot customization complete."
log "Output image: $OUTPUT"
log ""
log "Flash with Armbian Imager in EDL mode:"
log "  1. Use Armbian Imager, select this image."
log "  2. Hold EDL button on Q6A, connect USB-C."
log "  3. Flash using Qualcomm EDL protocol."
log "Docs: docs.radxa.com/en/dragon/q6a/other-system/armbian"
log ""
log "On first boot, the device will pull Ollama model + Docker images."

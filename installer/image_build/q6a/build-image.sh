#!/bin/bash
# build-image.sh – Convenience wrapper for the Q6A image customizer.
# Checks dependencies and delegates to customize-image.sh.
#
# Usage:
#   ./build-image.sh [options]   (same options as customize-image.sh)
#   ./build-image.sh --help
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

log() { echo "[persona-shell Q6A build] $*"; }
die() { echo "[persona-shell Q6A build] ERROR: $*" >&2; exit 1; }

[[ $EUID -ne 0 ]] && die "Must run as root (losetup requires privileges)."

# Check QEMU for AArch64 chroot support
if ! command -v qemu-aarch64-static &>/dev/null; then
    log "Installing QEMU user static + binfmt-support ..."
    apt-get install -y qemu-user-static binfmt-support
    update-binfmts --enable qemu-aarch64 2>/dev/null || true
fi

# Check required tools
for cmd in losetup mount chroot; do
    command -v "$cmd" &>/dev/null || die "$cmd not found."
done

log "Starting Q6A image build ..."
exec "${SCRIPT_DIR}/customize-image.sh" "$@"

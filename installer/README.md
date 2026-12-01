# Persona Shell – KI-Gerät-Installer / AI Device Installer

> **Sprache / Language:** [Deutsch](#deutsch) · [English](#english)

---

## Deutsch

### Was ist das?

Der **Persona Shell Installer** richtet ein lokales KI-Sprachgerät ein und
bietet zwei Nutzungswege:

| Weg | Beschreibung |
|---|---|
| **Interaktive CLI** | Menügesteuertes Tool (AliceCLI-Stil) zum Remote-Einrichten oder Image-Bauen |
| **install.sh** | Bootstrap-Skript; funktioniert auf dem Steuerungsrechner *und* direkt auf dem Gerät |

Das Gerät stellt danach diese Dienste bereit, die Home Assistant über das
Wyoming-Protokoll und die Ollama-API verbindet:

| Dienst | Protokoll | Port |
|---|---|---|
| wyoming-faster-whisper | Wyoming | 10300 |
| wyoming-piper | Wyoming | 10200 |
| wyoming-openwakeword | Wyoming | 10400 |
| Ollama (Qwen LLM) | HTTP REST | 11434 |

**Home Assistant** läuft auf einem separaten PC. Der Installer installiert
kein HA auf dem KI-Gerät. `custom_components/alice` wird per HACS auf der
HA-Seite installiert.

---

### Unterstützte Boards und Beschleunigung

#### Raspberry Pi 5 + AI HAT+ 2 (Hailo-10H)

**Hardware:** Hailo-10H, 40 TOPS (INT4), 8 GB eigenes LPDDR4X. Offizielles
GenAI-HAT für den Pi 5 (Markteinführung Januar 2026).

| Komponente | Backend | Status |
|---|---|---|
| **LLM** | hailo-ollama | Hailo-10H; gleiche HTTP-API wie Ollama; Qwen2.5-1.5B bei Launch. Fallback: Standard-Ollama CPU |
| **STT (Whisper)** | hailo-apps (Whisper-Base HEF) | Hailo-10H. Whisper-Small benötigt HailoRT 5.2.0 (manuell aus Dev Zone). Fallback: wyoming-faster-whisper CPU |
| **TTS (Piper)** | ONNX, CPU | Cortex-A76; schnell genug |
| **Wake Word** | wyoming-openwakeword, CPU | Hailo-Wake-Word-HEF-Modelle existieren, aber noch nicht in offiziellen Wyoming-Images |

**Quellen:**
- raspberrypi.com – *Introducing the Raspberry Pi AI HAT+ 2* (2026-01)
- hailo.ai Blog – *Bringing On-Device Generative AI to the Pi* (2026-02)
- github.com/hailo-ai/hailo-apps (v2a_demo README: Whisper-Base HEF bestätigt)
- Hailo Community Forum, März 2026 – Whisper-Small benötigt HailoRT 5.2.0

#### Radxa Dragon Q6A (QCS6490, 12 GB)

**Hardware:** Qualcomm QCS6490, Hexagon v68 HTP (NPU), Adreno 643L GPU, 12 GB LPDDR5.

> **Korrektur gegenüber vorheriger Version:** Die Aussage, der Q6A-NPU sei
> auf Armbian nicht nutzbar, war **falsch**. Die Hexagon v68 HTP
> funktioniert unter AArch64 Linux mit QAIRT SDK – von der Community
> auf Armbian bestätigt (2025–2026).

| Komponente | Backend | Status |
|---|---|---|
| **LLM** | Ollama (CPU, ARM NEON) | llama.cpp hat keinen QNN-Backend; Qwen2.5-3B läuft komfortabel auf 12 GB |
| **STT (Whisper)** | wyoming-faster-whisper CPU | QNN EP + ONNX Runtime möglich, benötigt Whisper QNN context binary |
| **TTS (Piper)** | ONNX, CPU | schnell genug |
| **Wake Word** | wyoming-openwakeword, CPU | — |
| **Hexagon v68 HTP** | QAIRT SDK | Installiert und geprobt; Whisper QNN context binary optional |
| **Adreno 643L / Vulkan** | Mesa Turnip | Installiert; Ollama GPU-Offload automatisch wenn Vulkan verfügbar |

**Quellen:**
- Qualcomm QAIRT Docs – QCS6490/QCM6490 als Linux-Ziel dokumentiert: `docs.qualcomm.com/doc/80-63442-10/`
- github.com/vladisUl/npu_runtime_armbian – QAIRT 2.42 auf Armbian, bestätigt
- forum.radxa.com – LLM auf Q6A NPU (Dez. 2025)
- olof-astrand.medium.com – QAIRT 2.49 auf Armbian Ubuntu 26.04 (Okt. 2026)

---

### Flashing-Hinweis (nicht Teil des Installers)

#### Raspberry Pi 5
Raspberry Pi Imager verwenden; SSH aktivieren, WLAN konfigurieren. Standard.

#### Radxa Dragon Q6A (UFS-interner Speicher)
Raspberry Pi Imager ist **nicht** geeignet. Der Q6A bootet von UFS-Flash.

1. Armbian-Image für Q6A mit **`-ufs`** im Dateinamen herunterladen.
2. Armbian Imager im **Qualcomm EDL-Modus** nutzen.
3. Aktuelle **Radxa UEFI-Firmware** sicherstellen.
- Anleitung: [docs.armbian.com – Writing the image](https://docs.armbian.com/getting-started/writing-the-image/)
- Board-Doku: [docs.radxa.com/en/dragon/q6a/other-system/armbian](https://docs.radxa.com/en/dragon/q6a/other-system/armbian)

---

### Nutzungswege / Usage paths

#### Weg 1: install.sh (empfohlen / recommended)

```bash
# Steuerungsrechner – Remote-Einrichtung
./installer/install.sh --host=192.168.1.50 --board=rpi_hailo

# Steuerungsrechner – Image bauen
sudo ./installer/install.sh --build-image --board=rpi_hailo \
  --image=/path/to/raspios.img --output=persona-shell-rpi.img

# Direkt auf dem Gerät (Local Mode)
./installer/install.sh --mode=local

# Vollständig skriptgesteuert (kein TTY)
./installer/install.sh --mode=local --board=q6a_armbian \
  --ollama-model=qwen2.5:3b --non-interactive
```

**Mode-Erkennung:** Ohne `--mode` erkennt `install.sh` die Architektur:
- ARM-Gerät → `local`
- x86 / andere → `control`

**Board-Erkennung:** Im Local Mode liest das Skript `/proc/device-tree/model`;
erkennt es "Raspberry Pi" oder "Radxa Dragon" automatisch.

#### Weg 2: Interaktive CLI

```bash
cd installer/
pip install -e .
persona-installer
```

Hauptmenü:
```
── Netzwerk / Network ──
  Geräte suchen / Discover devices
  Gerät verbinden / Connect to a device

── KI-Stack / AI Stack ──
  KI-Stack installieren / Install AI voice stack
  KI-Stack aktualisieren / Update AI stack
  Modelle verwalten / Manage models
  → Flash-Image erstellen / Build flash image   ← NEU

── Dienst / Service ──
  KI-Stack Dienst (start/stop/restart)
  Wyoming-Verbindungsinfos (für HA)
  Gerät neu starten / Reboot device

── Protokolle / Logs ──
  Protokolle anzeigen / View logs
```

#### Weg 3: Ansible direkt

```bash
cp installer/ansible/inventory.example.ini /tmp/inventory.ini
# Inventar anpassen
cd installer/ansible/
ansible-playbook site.yml -i /tmp/inventory.ini --ask-become-pass
```

---

### Image-Build

#### Raspberry Pi OS (sdm)

Der Image-Build nutzt [sdm](https://github.com/gitbls/sdm) (SD card Manager)
zum Einbacken von Paketen und Services:

```bash
# sdm einmalig installieren
curl -L https://raw.githubusercontent.com/gitbls/sdm/master/EZsdmInstaller | bash

# Image bauen (benötigt root wegen Loop-Mount)
sudo installer/image_build/rpi/build-image.sh \
  --image ~/Downloads/raspios-bookworm-arm64-lite.img \
  --output persona-shell-rpi.img \
  --wifi-ssid "MeinNetz" \
  --wifi-password "MeinPasswort"
```

**Was ins Image eingebacken wird:**
- hailo-all (Hailo-10H Treiber + HailoRT)
- hailo-ollama (wenn installierbar) oder Standard-Ollama-Binary
- Docker + Docker Compose
- docker-compose.yml (Wyoming-Dienste)
- First-Boot-Systemd-Service

**Erst beim ersten Boot:**
- Ollama-Modell Download (~1 GB)
- Docker-Images für Wyoming (~300–600 MB je Dienst)

#### Armbian / Radxa Dragon Q6A

Für den Q6A verwendet der Installer einen Chroot-basierten Ansatz
(kein voller Armbian Build Framework nötig):

```bash
# Benötigt: root, qemu-user-static, binfmt-support
sudo apt install qemu-user-static binfmt-support

sudo installer/image_build/q6a/build-image.sh \
  --image ~/Downloads/armbian-q6a-bookworm-ufs.img \
  --output persona-shell-q6a.img
```

Das Ausgabe-Image wird per **Armbian Imager + EDL** auf den Q6A geflasht
(nicht mit dd oder RPi Imager).

---

### Ansible-Struktur

```
installer/ansible/
├── site.yml                        # Haupt-Playbook
├── ansible.cfg
├── inventory.example.ini
├── inventory_localhost.ini         # Für Local Mode (install.sh --mode=local)
├── group_vars/
│   ├── all.yml                     # Gemeinsame Variablen
│   ├── rpi_hailo.yml               # RPi 5 + Hailo-10H Overrides
│   └── q6a_armbian.yml             # Q6A + QAIRT/Vulkan Overrides
└── roles/
    ├── common/                     # Basispakete, Zeit-Sync
    └── voice_stack/
        ├── tasks/
        │   ├── main.yml            # Docker, Ollama, Wyoming Compose
        │   ├── rpi_hailo.yml       # hailo-all, hailo-ollama, hailo-apps
        │   └── q6a_armbian.yml     # Mesa Vulkan, QAIRT-Probe
        └── templates/
            └── docker-compose.yml.j2
```

### Testen und Linting

```bash
cd installer/
python -m pytest tests -v

cd installer/ansible/
ansible-playbook --syntax-check site.yml \
  -e "board=rpi_hailo stack_dir=/tmp/voice ollama_model=qwen2.5:1.5b \
      whisper_model=tiny-int8 piper_voice=de_DE-thorsten-low"

ansible-lint site.yml

# Bash-Skripte
bash -n install.sh
bash -n image_build/rpi/build-image.sh
```

---

## English

### What is this?

The **Persona Shell Installer** sets up a local AI voice device and offers two paths:

| Path | Description |
|---|---|
| **Interactive CLI** | Menu-driven tool (AliceCLI style) for remote provisioning or image building |
| **install.sh** | Bootstrap script; works on the control machine *and* directly on the device |

After setup the device exposes:

| Service | Protocol | Port |
|---|---|---|
| wyoming-faster-whisper | Wyoming | 10300 |
| wyoming-piper | Wyoming | 10200 |
| wyoming-openwakeword | Wyoming | 10400 |
| Ollama (Qwen LLM) | HTTP REST | 11434 |

**Home Assistant** runs on a separate PC. The installer does not install HA on
the AI device. `custom_components/alice` is installed via HACS on the HA side.

---

### Supported boards and acceleration

#### Raspberry Pi 5 + AI HAT+ 2 (Hailo-10H)

**Hardware:** Hailo-10H, 40 TOPS (INT4), 8 GB dedicated LPDDR4X. Official
GenAI HAT for Pi 5 (launched January 2026).

| Component | Backend | Status |
|---|---|---|
| **LLM** | hailo-ollama | Hailo-10H; same HTTP API as Ollama; Qwen2.5-1.5B at launch. Fallback: standard Ollama CPU |
| **STT (Whisper)** | hailo-apps (Whisper-Base HEF) | Hailo-10H. Whisper-Small requires HailoRT 5.2.0 (manual from Dev Zone). Fallback: wyoming-faster-whisper CPU |
| **TTS (Piper)** | ONNX, CPU | Cortex-A76; fast enough |
| **Wake Word** | wyoming-openwakeword, CPU | Hailo HEF wake-word models exist but not yet in official Wyoming images |

**Sources:**
- raspberrypi.com – *Introducing the Raspberry Pi AI HAT+ 2* (2026-01)
- hailo.ai Blog – *Bringing On-Device Generative AI to the Pi* (2026-02)
- github.com/hailo-ai/hailo-apps (v2a_demo README: Whisper-Base HEF confirmed)
- Hailo Community Forum, March 2026 – Whisper-Small needs HailoRT 5.2.0

#### Radxa Dragon Q6A (QCS6490, 12 GB)

**Hardware:** Qualcomm QCS6490, Hexagon v68 HTP (NPU), Adreno 643L GPU, 12 GB LPDDR5.

> **Correction from previous version:** The claim that the Q6A NPU is unusable
> on Armbian was **incorrect**. The Hexagon v68 HTP works on AArch64 Linux
> via QAIRT SDK — confirmed by the community on Armbian (2025–2026).

| Component | Backend | Status |
|---|---|---|
| **LLM** | Ollama (CPU, ARM NEON) | llama.cpp has no QNN backend; Qwen2.5-3B runs comfortably on 12 GB |
| **STT (Whisper)** | wyoming-faster-whisper CPU | QNN EP + ONNX Runtime feasible with Whisper QNN context binary |
| **TTS (Piper)** | ONNX, CPU | fast enough |
| **Wake Word** | wyoming-openwakeword, CPU | — |
| **Hexagon v68 HTP** | QAIRT SDK | Installed and probed; Whisper QNN context binary optional |
| **Adreno 643L / Vulkan** | Mesa Turnip | Installed; Ollama GPU offload automatic when Vulkan available |

**Sources:**
- Qualcomm QAIRT Docs – QCS6490/QCM6490 documented as Linux target: `docs.qualcomm.com/doc/80-63442-10/`
- github.com/vladisUl/npu_runtime_armbian – QAIRT 2.42 on Armbian, confirmed
- forum.radxa.com – LLM on Q6A NPU (Dec 2025)
- olof-astrand.medium.com – QAIRT 2.49 on Armbian Ubuntu 26.04 (Oct 2026)

---

### Flashing note (not part of the installer)

#### Raspberry Pi 5
Use Raspberry Pi Imager; enable SSH, configure Wi-Fi. Standard procedure.

#### Radxa Dragon Q6A (internal UFS storage)
Raspberry Pi Imager is **not suitable**. The Q6A boots from internal UFS flash.

1. Download an Armbian image for Q6A with **`-ufs`** in the filename.
2. Use Armbian Imager in **Qualcomm EDL mode**.
3. Ensure current **Radxa UEFI firmware**.
- Docs: [docs.armbian.com – Writing the image](https://docs.armbian.com/getting-started/writing-the-image/)
- Board: [docs.radxa.com/en/dragon/q6a/other-system/armbian](https://docs.radxa.com/en/dragon/q6a/other-system/armbian)

---

### Usage paths

#### Path 1: install.sh (recommended)

```bash
# Control machine – remote provision
./installer/install.sh --host=192.168.1.50 --board=rpi_hailo

# Control machine – build image
sudo ./installer/install.sh --build-image --board=rpi_hailo \
  --image=/path/to/raspios.img --output=persona-shell-rpi.img

# Directly on the device (local mode)
./installer/install.sh --mode=local

# Fully non-interactive
./installer/install.sh --mode=local --board=q6a_armbian \
  --ollama-model=qwen2.5:3b --non-interactive
```

**Mode detection:** Without `--mode`, `install.sh` checks the architecture:
- ARM device → `local`
- x86 / other → `control`

**Board detection:** In local mode the script reads `/proc/device-tree/model`;
"Raspberry Pi" or "Radxa Dragon" is detected automatically.

#### Path 2: Interactive CLI

```bash
cd installer/
pip install -e .
persona-installer
```

New main menu item: **Build flash image** builds a fully baked image offline.

#### Path 3: Ansible directly

```bash
cp installer/ansible/inventory.example.ini /tmp/inventory.ini
# edit inventory.ini
cd installer/ansible/
ansible-playbook site.yml -i /tmp/inventory.ini --ask-become-pass
```

---

### Image build

#### Raspberry Pi OS (sdm)

Uses [sdm](https://github.com/gitbls/sdm) to bake packages and services into
the image:

```bash
# Install sdm once
curl -L https://raw.githubusercontent.com/gitbls/sdm/master/EZsdmInstaller | bash

# Build image (requires root for loop-mount)
sudo installer/image_build/rpi/build-image.sh \
  --image ~/Downloads/raspios-bookworm-arm64-lite.img \
  --output persona-shell-rpi.img \
  --wifi-ssid "MyNetwork" \
  --wifi-password "MyPassword"
```

**Baked into image:**
- hailo-all (Hailo-10H driver + HailoRT)
- hailo-ollama (if available) or standard Ollama binary
- Docker + Docker Compose
- docker-compose.yml (Wyoming services)
- First-boot systemd service

**Downloaded on first boot (too large to bake):**
- Ollama model (~1 GB)
- Docker images for Wyoming (~300–600 MB per service)

#### Armbian / Radxa Dragon Q6A

Uses a chroot-based approach (no full Armbian build framework needed):

```bash
# Requires: root, qemu-user-static, binfmt-support
sudo apt install qemu-user-static binfmt-support

sudo installer/image_build/q6a/build-image.sh \
  --image ~/Downloads/armbian-q6a-bookworm-ufs.img \
  --output persona-shell-q6a.img
```

The output image is flashed via **Armbian Imager + EDL** (not dd or RPi Imager).

---

### Tests and linting

```bash
cd installer/
python -m pytest tests -v

cd installer/ansible/
ansible-playbook --syntax-check site.yml \
  -e "board=rpi_hailo stack_dir=/tmp/voice ollama_model=qwen2.5:1.5b \
      whisper_model=tiny-int8 piper_voice=de_DE-thorsten-low"

ansible-lint site.yml

bash -n install.sh
bash -n image_build/rpi/build-image.sh
```

---

### Design notes vs. AliceCLI

| AliceCLI feature | Persona Shell Installer |
|---|---|
| SD card flashing (balena-cli) | Not in CLI; image build scripts + sdm (RPi) / chroot (Q6A) |
| Sound device (seeed-voicecard) | Not included — Wyoming handles audio I/O |
| Alice satellite install | Not applicable — HA is the satellite here |
| Bug reporting toggle | Not applicable |
| HA container install | Removed — HA runs on a separate PC |
| custom_components copy | Not on the AI device — deployed via HACS on HA |
| InquirerPy menu UX | Retained |
| SSH connectivity pre-check | Retained (paramiko) |
| LAN device discovery | Retained (nmap / socket fallback) |

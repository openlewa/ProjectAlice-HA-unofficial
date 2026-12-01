# Persona Shell – KI-Gerät-Installer / AI Device Installer

> **Sprache / Language:** [Deutsch](#deutsch) · [English](#english)

---

## Deutsch

### Was ist das?

Der **Persona Shell Installer** ist ein interaktives, menügesteuertes Kommandozeilenprogramm im Stil von [AliceCLI](https://github.com/project-alice-assistant/AliceCLI).

Er verbindet sich per SSH mit einem lokalen KI-Sprachgerät und richtet darauf den vollständigen **KI-Sprachstack** ein, den Home Assistant über das Wyoming-Protokoll und die Ollama-API nutzt:

| Dienst | Protokoll | Port | Funktion |
|---|---|---|---|
| **wyoming-faster-whisper** | Wyoming | 10300 | Sprache-zu-Text (STT) |
| **wyoming-piper** | Wyoming | 10200 | Text-zu-Sprache (TTS) |
| **wyoming-openwakeword** | Wyoming | 10400 | Weckwort-Erkennung |
| **Ollama (Qwen)** | HTTP REST | 11434 | LLM für Persona Shell |

**Home Assistant** läuft auf einem separaten PC und wird von diesem Installer nicht installiert. Die Persona Shell Integration (`custom_components/alice`) wird per HACS auf der HA-Seite installiert.

### Unterstützte Boards

| Board | OS | Beschleunigung |
|---|---|---|
| **Raspberry Pi 5 + AI HAT** (Hailo-8L, 13 TOPS) | Raspberry Pi OS (Bookworm 64-bit) | Hailo-Treiber installiert; Wake-Word-Beschleunigung geplant (s. u.) |
| **Radxa Dragon Q6A** (QCS6490, 12 GB LPDDR5) | Armbian (Ubuntu/Debian) | Vulkan via Mesa Turnip (Adreno 643L); CPU-Fallback |

#### Beschleunigung – ehrliche Einschätzung

**Raspberry Pi 5 + Hailo-8L:**
- Der Installer installiert `hailo-all` (HailoRT + PCIe-Treiber).
- `wyoming-openwakeword` läuft heute auf CPU (Cortex-A76). Hailo-Wake-Word-Unterstützung ist in der Planung (`hailo-rpi5-examples`), aber noch nicht in den offiziellen Wyoming-Images.
- STT / TTS / LLM laufen auf CPU. Für `tiny-int8` Whisper und Qwen 1.5B ist das ausreichend.

**Radxa Dragon Q6A (QCS6490):**
- **Hexagon 696 NPU**: Nicht unterstützt. Das Qualcomm QNN SDK ist nur auf Android/Windows verfügbar – kein Linux-Pfad für Armbian.
- **Adreno 643L GPU / Vulkan**: Der Installer installiert Mesa-Turnip-Treiber (`mesa-vulkan-drivers`). Wenn `vulkaninfo` ein Adreno-Gerät meldet, nutzt Ollama (llama.cpp Vulkan-Backend) die GPU automatisch. CPU-Fallback (ARM NEON, 4× Kryo Gold A78) wenn Vulkan nicht verfügbar.
- Qwen 2.5 3B läuft komfortabel im CPU-Modus auf dem 12-GB-Gerät.

### Flashing-Hinweis (nicht Teil des Installers)

Der Installer setzt ein bereits geflashtes und bootfähiges Gerät voraus.

- **Raspberry Pi**: Raspberry Pi Imager verwenden – Standard-Methode, SSH aktivieren, WLAN konfigurieren.
- **Radxa Dragon Q6A** (UFS-Speicher): Raspberry Pi Imager ist **nicht** geeignet. Der Q6A bootet intern von UFS-Flash. Vorgehen:
  1. Armbian-Image für Q6A herunterladen (Dateiname mit `-ufs` wählen).
  2. Armbian Imager im Qualcomm EDL-Modus nutzen.
  3. Aktuelle Radxa UEFI-Firmware sicherstellen.
  - Anleitung: [docs.armbian.com – Writing the image](https://docs.armbian.com/getting-started/writing-the-image/) und [docs.radxa.com – Q6A Armbian](https://docs.radxa.com/en/dragon/q6a/other-system/armbian)

### Voraussetzungen

**Steuerungsrechner (dein PC/Mac/Linux):**
- Python ≥ 3.10
- Ansible: `pip install ansible`
- SSH-Zugang zum Zielgerät

**Zielgerät:**
- Raspberry Pi OS oder Armbian mit SSH
- Internetverbindung (für Docker, Ollama, Modelle)

### Installation des Installers

```bash
cd installer/
pip install -e .
```

Oder ohne Installation:

```bash
pip install -r installer/requirements.txt
python -m persona_installer
```

### Verwendung

```bash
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

── Dienst / Service ──
  KI-Stack Dienst (start/stop/restart)
  Wyoming-Verbindungsinfos (für HA)
  Gerät neu starten / Reboot device

── Protokolle / Logs ──
  Protokolle anzeigen / View logs
```

#### Installationsablauf

1. **Gerät verbinden** – IP, SSH-Benutzer, Authentifizierung. Verbindung wird geprüft.
2. **Board wählen** – Raspberry Pi 5 + AI HAT **oder** Radxa Dragon Q6A. Pflichtschritt.
3. **Modelle wählen** – Qwen-Modell, Whisper-Größe, Piper-Stimme.
4. **Dienste aktivieren** – Ollama, Whisper, Piper, openWakeWord ein-/ausschalten.
5. **Stack-Verzeichnis** – Pfad auf dem Gerät bestätigen.
6. **Zusammenfassung bestätigen** → Ansible-Playbook startet.

Nach der Installation werden Wyoming-Verbindungsinfos angezeigt.

#### Home Assistant verbinden

Nach der Installation diese Einträge in HA → Einstellungen → Geräte & Dienste hinzufügen:

- **Wyoming** → STT: `<Geräte-IP>:10300` (Faster Whisper)
- **Wyoming** → TTS: `<Geräte-IP>:10200` (Piper)
- **Wyoming** → Wake Word: `<Geräte-IP>:10400` (openWakeWord)
- **Ollama**: `http://<Geräte-IP>:11434`, Modell: z.B. `qwen2.5:3b`

#### Modelle nachträglich verwalten

```
Menü → Modelle verwalten → Ollama-Modell herunterladen
```

Oder manuell auf dem Gerät:

```bash
ollama pull qwen2.5:7b
```

#### Ansible manuell ausführen

```bash
cp installer/ansible/inventory.example.ini /tmp/inventory.ini
# inventory.ini anpassen
cd installer/ansible
ansible-playbook site.yml -i /tmp/inventory.ini --ask-become-pass
```

#### Nur aktualisieren

```bash
ansible-playbook site.yml -i inventory.ini \
  -e "board=rpi_hailo" --tags update --ask-become-pass
```

### Ansible-Struktur

```
installer/ansible/
├── site.yml                        # Haupt-Playbook
├── ansible.cfg
├── inventory.example.ini
├── group_vars/
│   ├── all.yml                     # Gemeinsame Variablen
│   ├── rpi_hailo.yml               # RPi 5 + Hailo Overrides
│   └── q6a_armbian.yml             # Q6A Overrides
└── roles/
    ├── common/                     # Basispakete, Zeit-Sync
    └── voice_stack/                # Docker, Ollama, Wyoming-Dienste
        ├── tasks/
        │   ├── main.yml
        │   ├── rpi_hailo.yml       # Hailo-Treiber-Installation
        │   └── q6a_armbian.yml     # Mesa Vulkan, Armbian-Hinweis
        └── templates/
            └── docker-compose.yml.j2
```

### Tags

| Tag | Beschreibung |
|---|---|
| `full` | Vollständige Installation |
| `voice` | Nur voice_stack-Rolle |
| `update` | Ollama-Modell neu ziehen + Container neu starten |
| `common` | Nur Basispakete |

### Testen und Linting

```bash
cd installer/
python -m pytest tests -v

cd installer/ansible/
ansible-playbook --syntax-check site.yml \
  -e "board=rpi_hailo stack_dir=/tmp/voice ollama_model=qwen2.5:1.5b \
      whisper_model=tiny-int8 piper_voice=de_DE-thorsten-low"

ansible-lint site.yml
```

### Warum kein custom_components kopieren?

`custom_components/alice` läuft auf dem **Home Assistant-Rechner**, nicht auf dem KI-Gerät. Der Installer richtet das KI-Gerät ein; die HA-Integration wird per HACS auf HA installiert. Das Kopieren auf das KI-Gerät würde keinen Zweck erfüllen.

---

## English

### What is this?

The **Persona Shell Installer** is an interactive, menu-driven command-line tool inspired by [AliceCLI](https://github.com/project-alice-assistant/AliceCLI).

It connects to a local AI voice device over SSH and sets up the **AI voice stack** that Home Assistant connects to via the Wyoming protocol and Ollama API:

| Service | Protocol | Port | Function |
|---|---|---|---|
| **wyoming-faster-whisper** | Wyoming | 10300 | Speech-to-Text (STT) |
| **wyoming-piper** | Wyoming | 10200 | Text-to-Speech (TTS) |
| **wyoming-openwakeword** | Wyoming | 10400 | Wake word detection |
| **Ollama (Qwen)** | HTTP REST | 11434 | LLM for Persona Shell |

**Home Assistant** runs on a separate PC and is not installed by this installer. The Persona Shell integration (`custom_components/alice`) is installed via HACS on the HA side.

### Supported boards

| Board | OS | Acceleration |
|---|---|---|
| **Raspberry Pi 5 + AI HAT** (Hailo-8L, 13 TOPS) | Raspberry Pi OS (Bookworm 64-bit) | Hailo driver installed; wake word acceleration planned (see below) |
| **Radxa Dragon Q6A** (QCS6490, 12 GB LPDDR5) | Armbian (Ubuntu/Debian) | Vulkan via Mesa Turnip (Adreno 643L); CPU fallback |

#### Acceleration – honest assessment

**Raspberry Pi 5 + Hailo-8L:**
- The installer installs `hailo-all` (HailoRT + PCIe driver).
- `wyoming-openwakeword` currently runs on CPU (Cortex-A76). Hailo wake word support is in progress (`hailo-rpi5-examples`) but not yet in the official Wyoming images.
- STT / TTS / LLM run on CPU. Sufficient for `tiny-int8` Whisper and Qwen 1.5B.

**Radxa Dragon Q6A (QCS6490):**
- **Hexagon 696 NPU**: Not supported. The Qualcomm QNN SDK is only available on Android/Windows – no Linux path for Armbian.
- **Adreno 643L GPU / Vulkan**: The installer installs Mesa Turnip drivers (`mesa-vulkan-drivers`). If `vulkaninfo` reports an Adreno device, Ollama (llama.cpp Vulkan backend) uses the GPU automatically. CPU fallback (ARM NEON, 4× Kryo Gold A78) when Vulkan is unavailable.
- Qwen 2.5 3B runs comfortably in CPU mode on the 12 GB device.

### Flashing note (not part of the installer)

The installer assumes a flashed, bootable device.

- **Raspberry Pi**: Use Raspberry Pi Imager – standard method, enable SSH, configure Wi-Fi.
- **Radxa Dragon Q6A** (UFS storage): Raspberry Pi Imager is **not suitable**. The Q6A boots from internal UFS flash. Steps:
  1. Download an Armbian image for Q6A (choose the filename with `-ufs`).
  2. Use Armbian Imager in Qualcomm EDL mode.
  3. Ensure current Radxa UEFI firmware.
  - Docs: [docs.armbian.com – Writing the image](https://docs.armbian.com/getting-started/writing-the-image/) and [docs.radxa.com – Q6A Armbian](https://docs.radxa.com/en/dragon/q6a/other-system/armbian)

### Prerequisites

**Control machine (your PC/Mac/Linux):**
- Python ≥ 3.10
- Ansible: `pip install ansible`
- SSH access to the target device

**Target device:**
- Raspberry Pi OS or Armbian with SSH
- Internet connection (for Docker, Ollama, models)

### Installing the installer

```bash
cd installer/
pip install -e .
```

Or without installing:

```bash
pip install -r installer/requirements.txt
python -m persona_installer
```

### Usage

```bash
persona-installer
```

Main menu:

```
── Network ──
  Discover devices
  Connect to a device

── AI Stack ──
  Install AI voice stack
  Update AI stack
  Manage models

── Service ──
  AI stack service (start/stop/restart)
  Wyoming connection info (for HA)
  Reboot device

── Logs ──
  View logs
```

#### Installation flow

1. **Connect to device** – IP, SSH user, authentication. Connection is tested.
2. **Select board** – Raspberry Pi 5 + AI HAT **or** Radxa Dragon Q6A. Mandatory step.
3. **Select models** – Qwen model, Whisper size, Piper voice.
4. **Toggle services** – enable/disable Ollama, Whisper, Piper, openWakeWord.
5. **Stack directory** – confirm path on the device.
6. **Confirm summary** → Ansible playbook starts.

Wyoming connection info is displayed after a successful install.

#### Connecting Home Assistant

After installation, add these entries in HA → Settings → Devices & Services:

- **Wyoming** → STT: `<device-ip>:10300` (Faster Whisper)
- **Wyoming** → TTS: `<device-ip>:10200` (Piper)
- **Wyoming** → Wake Word: `<device-ip>:10400` (openWakeWord)
- **Ollama**: `http://<device-ip>:11434`, model: e.g. `qwen2.5:3b`

#### Manage models later

```
Menu → Manage models → Pull Ollama model
```

Or manually on the device:

```bash
ollama pull qwen2.5:7b
```

#### Run Ansible manually

```bash
cp installer/ansible/inventory.example.ini /tmp/inventory.ini
# edit inventory.ini
cd installer/ansible
ansible-playbook site.yml -i /tmp/inventory.ini --ask-become-pass
```

#### Update only

```bash
ansible-playbook site.yml -i inventory.ini \
  -e "board=rpi_hailo" --tags update --ask-become-pass
```

### Ansible layout

```
installer/ansible/
├── site.yml                        # Main playbook
├── ansible.cfg
├── inventory.example.ini
├── group_vars/
│   ├── all.yml                     # Shared defaults
│   ├── rpi_hailo.yml               # RPi 5 + Hailo overrides
│   └── q6a_armbian.yml             # Q6A overrides
└── roles/
    ├── common/                     # Base packages, time sync
    └── voice_stack/                # Docker, Ollama, Wyoming services
        ├── tasks/
        │   ├── main.yml
        │   ├── rpi_hailo.yml       # Hailo driver install
        │   └── q6a_armbian.yml     # Mesa Vulkan, Armbian note
        └── templates/
            └── docker-compose.yml.j2
```

### Tags

| Tag | Description |
|---|---|
| `full` | Full install |
| `voice` | voice_stack role only |
| `update` | Re-pull Ollama model + restart containers |
| `common` | Base packages only |

### Tests and linting

```bash
cd installer/
python -m pytest tests -v

cd installer/ansible/
ansible-playbook --syntax-check site.yml \
  -e "board=rpi_hailo stack_dir=/tmp/voice ollama_model=qwen2.5:1.5b \
      whisper_model=tiny-int8 piper_voice=de_DE-thorsten-low"

ansible-lint site.yml
```

### Why not copy custom_components?

`custom_components/alice` runs on the **Home Assistant machine**, not on the AI device. This installer prepares the AI device; the HA integration is installed via HACS on the HA side. Copying it to the AI device would serve no purpose.

---

### Design notes vs. AliceCLI

| AliceCLI feature | Persona Shell Installer |
|---|---|
| SD card flashing (balena-cli) | Not included — see flashing note above |
| Sound device install (seeed-voicecard) | Not included — Wyoming handles voice I/O; audio hardware is board-specific |
| Alice satellite install | Not applicable — HA is the satellite here via Wyoming |
| Bug reporting toggle | Not applicable |
| HA container install | Removed — HA runs on a separate PC |
| custom_components copy | Removed — deployed via HACS on HA side |
| InquirerPy menu UX | Retained |
| SSH connectivity pre-check | Retained (paramiko) |
| LAN device discovery | Retained (nmap / socket fallback) |

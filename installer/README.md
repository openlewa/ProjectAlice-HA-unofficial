# Persona Shell – Installer

> **Sprache / Language:** [Deutsch](#deutsch) · [English](#english)

---

## Deutsch

### Was ist das?

Der **Persona Shell Installer** ist ein interaktives, menügesteuertes Kommandozeilenprogramm im Stil von [AliceCLI](https://github.com/project-alice-assistant/AliceCLI).  
Er verbindet sich per SSH mit einem Zielgerät (Raspberry Pi oder Armbian-Board) und führt dort automatisch **Ansible-Playbooks** aus, um:

- **Docker** und **Home Assistant** als Container zu installieren (falls noch nicht vorhanden), oder
- die **Persona Shell**-Integration (`custom_components/alice`) in eine bereits laufende Home Assistant-Instanz zu kopieren.
- optional den **Containment Alarm Skill** (`custom_components/alice_containment_alarm`) zu installieren.

### Unterstützte Betriebssysteme

| Betriebssystem | Arch | Docker-Methode |
|---|---|---|
| **Raspberry Pi OS** (Bookworm / Bullseye 64-bit) | arm64, armhf | Convenience-Script von get.docker.com |
| **Armbian** (Ubuntu / Debian) | arm64, armhf | Offizielles Docker-APT-Repository |

Die OS-Wahl wird als `target_os`-Variable an Ansible übergeben.  
OS-spezifische Schritte (Paketvarianten, Docker-Installationsmethode, Benutzer, Raspberry-Pi-Boot-Konfiguration) werden in dedizierten Ansible-Rollen und Group-Vars behandelt.

### Voraussetzungen

**Auf dem Steuerungsrechner (deinem PC/Mac/Linux-Rechner):**
- Python ≥ 3.10
- `ansible` und `ansible-playbook` im PATH:
  ```bash
  pip install ansible
  ```
- SSH-Zugang zum Zielgerät (Passwort oder SSH-Schlüssel)

**Auf dem Zielgerät:**
- Raspberry Pi OS oder Armbian mit SSH-Zugang
- Internetverbindung (zum Herunterladen von Docker und Home Assistant)

### Installation des Installers

```bash
cd installer/
pip install -e .
```

Oder ohne Installation:

```bash
cd installer/
pip install -r requirements.txt
python -m persona_installer
```

### Verwendung

```bash
persona-installer
```

Das Hauptmenü zeigt:

```
── Netzwerk / Network ──
  Geräte suchen / Discover devices
  Gerät verbinden / Connect to a device

── Einrichten / Setup ──
  Persona Shell installieren / Install Persona Shell
  Persona Shell aktualisieren / Update Persona Shell

── Dienst / Service ──
  Home Assistant Dienst / Service (start/stop/restart)
  Gerät neu starten / Reboot device

── Protokolle / Logs ──
  Protokolle anzeigen / View logs
```

#### Installationsablauf

1. **Gerät verbinden** – IP-Adresse, SSH-Benutzer und Authentifizierung eingeben.  
   Die Verbindung wird vor dem Fortfahren geprüft.
2. **Betriebssystem wählen** – Raspberry Pi OS oder Armbian.  
   Dies ist eine Pflichtauswahl und bestimmt die OS-spezifischen Ansible-Rollen.
3. **Installationsmodus wählen**:
   - *Vollständig*: Installiert Docker + Home Assistant + Persona Shell
   - *Nur Integration*: Kopiert Persona Shell in eine vorhandene HA-Instanz
4. **Konfiguration**: HA-Verzeichnis, HA-Version, Start-Persona, Containment Alarm Skill.
5. **Zusammenfassung bestätigen** → Ansible-Playbook wird gestartet.

#### Ansible manuell ausführen

```bash
# Inventar anpassen (siehe ansible/inventory.example.ini)
cp installer/ansible/inventory.example.ini /tmp/my-inventory.ini
nano /tmp/my-inventory.ini

cd installer/ansible
ansible-playbook site.yml -i /tmp/my-inventory.ini --ask-become-pass
```

#### Nur die Integration aktualisieren

```bash
ansible-playbook site.yml -i inventory.ini \
  -e "target_os=rpi_os" \
  --tags update \
  --ask-become-pass
```

### Ansible-Struktur

```
installer/ansible/
├── site.yml                   # Haupt-Playbook
├── ansible.cfg
├── inventory.example.ini      # Vorlage für das Inventar
├── group_vars/
│   ├── all.yml                # Gemeinsame Variablen
│   ├── rpi_os.yml             # Raspberry Pi OS–Overrides
│   └── armbian.yml            # Armbian-Overrides
└── roles/
    ├── common/                # Basispakete, Zeit-Sync
    ├── home_assistant/        # Docker + HA Container
    │   ├── tasks/rpi_os.yml   # RPi-spezifisch
    │   └── tasks/armbian.yml  # Armbian-spezifisch
    └── persona_shell/         # custom_components kopieren
```

### Playbook-Tags

| Tag | Beschreibung |
|---|---|
| `full` | Vollständige Installation (common + home_assistant + persona_shell) |
| `integration` | Nur Integration (persona_shell-Rolle) |
| `update` | Nur Persona Shell aktualisieren |
| `common` | Nur Basispakete |

### Testen und Linting

```bash
# CLI-Tests
cd installer/
python -m pytest tests -v

# Ansible Syntax-Check
cd installer/ansible/
ansible-playbook --syntax-check site.yml \
  -e "target_os=rpi_os ha_config_dir=/tmp/ha ha_version=stable initial_persona=redqueen install_containment_skill=true"

# ansible-lint
ansible-lint site.yml
```

### HACS

Persona Shell ist HACS-kompatibel. Für automatische Aktualisierungen:

1. HACS in Home Assistant installieren.
2. Dieses Repository als **Custom Repository** (Kategorie: Integration) hinzufügen.
3. Persona Shell über HACS installieren und aktualisieren.

---

## English

### What is this?

The **Persona Shell Installer** is an interactive, menu-driven command-line tool inspired by [AliceCLI](https://github.com/project-alice-assistant/AliceCLI).  
It connects to a target device (Raspberry Pi or Armbian board) over SSH and runs **Ansible playbooks** to:

- Install **Docker** and **Home Assistant** as a container (if not already present), or
- copy the **Persona Shell** integration (`custom_components/alice`) to an already-running Home Assistant instance.
- Optionally install the **Containment Alarm Skill** (`custom_components/alice_containment_alarm`).

### Supported Operating Systems

| OS | Arch | Docker install method |
|---|---|---|
| **Raspberry Pi OS** (Bookworm / Bullseye 64-bit) | arm64, armhf | Convenience script from get.docker.com |
| **Armbian** (Ubuntu / Debian) | arm64, armhf | Official Docker APT repository |

The OS choice is passed to Ansible as the `target_os` variable.  
OS-specific steps (package names, Docker install path, user/group setup, Raspberry Pi boot config) are handled in dedicated Ansible roles and group_vars.

### Prerequisites

**On the control machine (your PC/Mac/Linux box):**
- Python ≥ 3.10
- `ansible` and `ansible-playbook` on the PATH:
  ```bash
  pip install ansible
  ```
- SSH access to the target device (password or SSH key)

**On the target device:**
- Raspberry Pi OS or Armbian with SSH enabled
- Internet connection (to download Docker and Home Assistant)

### Installing the Installer

```bash
cd installer/
pip install -e .
```

Or without installing:

```bash
cd installer/
pip install -r requirements.txt
python -m persona_installer
```

### Usage

```bash
persona-installer
```

The main menu offers:

```
── Network ──
  Discover devices on network
  Connect to a device

── Setup ──
  Install Persona Shell
  Update Persona Shell

── Service ──
  Home Assistant service (start/stop/restart)
  Reboot device

── Logs ──
  View logs
```

#### Installation flow

1. **Connect to device** – enter IP address, SSH user and authentication.  
   The connection is tested before proceeding.
2. **Select target OS** – Raspberry Pi OS or Armbian.  
   This is a hard requirement that drives OS-specific Ansible roles.
3. **Select install mode**:
   - *Full*: installs Docker + Home Assistant + Persona Shell
   - *Integration only*: copies Persona Shell into an existing HA instance
4. **Configure**: HA config directory, HA version, initial persona, Containment Alarm Skill.
5. **Confirm summary** → Ansible playbook is launched.

#### Running Ansible manually

```bash
# Customize the inventory (see ansible/inventory.example.ini)
cp installer/ansible/inventory.example.ini /tmp/my-inventory.ini
nano /tmp/my-inventory.ini

cd installer/ansible
ansible-playbook site.yml -i /tmp/my-inventory.ini --ask-become-pass
```

#### Update the integration only

```bash
ansible-playbook site.yml -i inventory.ini \
  -e "target_os=rpi_os" \
  --tags update \
  --ask-become-pass
```

### Ansible layout

```
installer/ansible/
├── site.yml                   # Main playbook
├── ansible.cfg
├── inventory.example.ini      # Inventory template
├── group_vars/
│   ├── all.yml                # Shared defaults
│   ├── rpi_os.yml             # Raspberry Pi OS overrides
│   └── armbian.yml            # Armbian overrides
└── roles/
    ├── common/                # Base packages, time sync
    ├── home_assistant/        # Docker + HA container
    │   ├── tasks/rpi_os.yml   # RPi-specific steps
    │   └── tasks/armbian.yml  # Armbian-specific steps
    └── persona_shell/         # Copy custom_components
```

### Playbook tags

| Tag | Description |
|---|---|
| `full` | Full install (common + home_assistant + persona_shell) |
| `integration` | Integration only (persona_shell role) |
| `update` | Update Persona Shell only |
| `common` | Base packages only |

### Tests and linting

```bash
# CLI tests
cd installer/
python -m pytest tests -v

# Ansible syntax check
cd installer/ansible/
ansible-playbook --syntax-check site.yml \
  -e "target_os=rpi_os ha_config_dir=/tmp/ha ha_version=stable initial_persona=redqueen install_containment_skill=true"

# ansible-lint
ansible-lint site.yml
```

### HACS

Persona Shell is HACS-compatible. For automatic updates:

1. Install HACS in Home Assistant.
2. Add this repository as a **Custom Repository** (category: Integration).
3. Install and update Persona Shell via HACS.

---

### Design notes / Abgrenzung von AliceCLI

| AliceCLI feature | Persona Shell Installer |
|---|---|
| SD card flashing (balena-cli) | Not included — use Raspberry Pi Imager |
| Sound device install (seeed-voicecard) | Not included — Wyoming handles voice services; hardware setup is board-specific |
| Alice satellite install | Not included — not part of Persona Shell yet |
| Bug reporting toggle | Not applicable — Persona Shell has its own issue tracker |
| SSH-based ad-hoc commands | Replaced by Ansible playbooks for idempotency and OS portability |
| InquirerPy menu UX | Retained — same library, adapted menu structure |

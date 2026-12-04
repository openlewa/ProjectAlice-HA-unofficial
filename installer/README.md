# Persona Shell – KI-Gerät-Installer / AI Device Installer

> **Sprache / Language:** [Deutsch](#deutsch) · [English](#english)

---

## Deutsch

### Was ist das?

Der **Persona Shell Installer** richtet ein lokales KI-Sprachgerät ein.
Er bereitet das Boot-Medium für den ersten SSH-losen Start vor, wartet
bis das Gerät erreichbar ist, und provisioniert dann den KI-Stack per Ansible.

**Unterstützte Geräte:**
- Raspberry Pi 5 + AI HAT+ 2 (Hailo-10H)
- Radxa Dragon Q6A (QCS6490 / 12 GB)

**Dienste nach der Installation:**

| Dienst | Protokoll | Port |
|---|---|---|
| wyoming-faster-whisper | Wyoming | 10300 |
| wyoming-piper | Wyoming | 10200 |
| wyoming-openwakeword | Wyoming | 10400 |
| Ollama / hailo-ollama (Qwen LLM) | HTTP REST | 11434 |

Die Dienste laufen **nativ als systemd-Units**, jeder Wyoming-Dienst in einem eigenen venv unter `/opt/persona-shell/<dienst>/venv`. Container und zusätzliche Ansible-Collections werden nicht installiert.

| Unit | Paket (pip) | Startbefehl |
|---|---|---|
| `wyoming-faster-whisper` | `wyoming-faster-whisper` | `--stt-library faster-whisper --model … --uri tcp://0.0.0.0:10300 --data-dir/--download-dir` |
| `wyoming-piper` | `wyoming-piper` (Python ≥ 3.10) | `--voice … --uri tcp://0.0.0.0:10200 --data-dir/--download-dir` |
| `wyoming-openwakeword` | `wyoming-openwakeword` | `--uri tcp://0.0.0.0:10400 --custom-model-dir` |
| `ollama` | offizielles `install.sh` | systemd-Unit von Ollama, Drop-in `OLLAMA_HOST=0.0.0.0:11434` |
| `hailo-ollama` | Binärdatei, falls vorhanden | `OLLAMA_HOST=0.0.0.0:11434` (Upstream-Default ist Port 8000) |

Systembenutzer ist `persona` (nologin). Modell- und Stimmdateien liegen in `/opt/persona-shell/<dienst>/data`.

**Python:** Trixie liefert 3.13, das alle drei Pakete ausweisen. `wyoming-piper` verlangt ≥ 3.10; die Classifier enden bei 3.13. Liegt das System-Python ausserhalb 3.10–3.13 (zum Beispiel 3.14 auf neuerem Ubuntu/Armbian), installiert die Rolle [uv](https://github.com/astral-sh/uv) und baut die venvs mit CPython 3.12. Ein deadsnakes-PPA wird nicht verwendet.

**Hailo / QAIRT** bleiben native Pakete: `hailo-all` (apt), `hailo_apps` im venv mit `--system-site-packages`, QAIRT-Probe auf dem Q6A. Fehlt `hailo-ollama`, startet die Rolle das normale Ollama. STT bleibt `wyoming-faster-whisper` (CPU), solange es keine Wyoming-Brücke für das Hailo-HEF gibt.

Logs: `journalctl -u wyoming-faster-whisper` (analog piper, openwakeword, ollama, hailo-ollama).

Quellen: [OHF-Voice/wyoming-faster-whisper](https://github.com/OHF-Voice/wyoming-faster-whisper), [OHF-Voice/wyoming-piper](https://github.com/OHF-Voice/wyoming-piper), [rhasspy/wyoming-openwakeword](https://github.com/rhasspy/wyoming-openwakeword), [hailo_model_zoo_genai USAGE.rst](https://github.com/hailo-ai/hailo_model_zoo_genai/blob/main/docs/USAGE.rst).

Home Assistant läuft auf einem separaten PC; `custom_components/alice` wird per HACS installiert.

---

### Übersicht Nutzungswege

```
1. Boot-Medium flashen  (RPi Imager / Armbian Imager + EDL)
2. Boot-Medium vorbereiten  →  persona-installer prepare-boot
                              oder install.sh (--boot-path / --image)
3. Gerät starten  →  cloud-init (Trixie) / firstrun.sh (Bookworm) / Armbian autoconfig
4. SSH erreichbar  →  Ansible provisioniert den KI-Stack
```

---

### Boot-Medium-Vorbereitung

#### Raspberry Pi OS Trixie (Debian 13, Hailo-10H) — Standard

**Mechanismus:** cloud-init NoCloud auf der FAT32-Boot-Partition, wie Raspberry Pi Imager 2.x es schreibt. Die leere Datei `ssh` wird immer zusätzlich angelegt.

Aktuelle Images (ab 24. November 2025) enthalten bereits `meta-data`, `network-config` und `user-data`. `user-data` muss mit `#cloud-config` beginnen.

| Datei | Zweck |
|---|---|
| `user-data` | Hostname, Benutzer (SHA-512-`passwd`), SSH-Key, Locale, Zeitzone, `enable_ssh: true` |
| `network-config` | Netplan v2, Renderer NetworkManager; Ethernet DHCP und optional WLAN |
| `meta-data` | `instance-id` und `local-hostname`, damit die NoCloud-Datasource läuft |
| `ssh` | Leere Datei; SSH-Daemon an, unabhängig vom cloud-init-Pfad |

**WLAN:** `regulatory-domain` plus `access-points` unter `wifis.wlan0`. `wpa_supplicant.conf` gilt seit Bookworm nicht mehr.

**Erkennung (`--rpi-release`, Standard `auto`):**

| Wert | Verhalten |
|---|---|
| `auto` | `user-data` / `meta-data` / `network-config` auf der Boot-Partition → cloud-init. Sonst, wenn `issue.txt` oder `/etc/os-release` Bookworm, Debian 12 oder Trixie *ohne* diese Dateien nennt (Image vom 2025-10-01) → `firstrun.sh`. Unlesbares Medium → cloud-init. |
| `trixie` | Immer cloud-init |
| `bookworm` | Immer `firstrun.sh` + `userconf.txt` + `cmdline.txt`-Hook |

**Image vor dem Flashen** (`--image datei.img` oder `.img.xz`):

- `.img.xz` wird zuerst entpackt (Nachbar-Datei ohne `.xz`).
- Mit Root: `losetup --find --show -P`, Boot-Partition `p1` einhängen, Dateien schreiben.
- Ohne Root: `sfdisk -d` liefert den Startsektor, Offset = Start × Sektorgröße, dann `mcopy -o -i image.img@@OFFSET`. Paket `mtools`.

`--boot-path` bleibt für eine bereits geflashte, eingehängte Karte.

**Quellen:**
- Raspberry Pi, „Cloud-init on Raspberry Pi OS“ (Images vom 24.11.2025):
  [raspberrypi.com/news/cloud-init-on-raspberry-pi-os](https://www.raspberrypi.com/news/cloud-init-on-raspberry-pi-os/)
- Imager-Formate (`systemd` vs `cloudinit-rpi`; Bookworm und Trixie 2025-10-01 = firstrun, aktuelles Trixie = cloud-init):
  [github.com/raspberrypi/rpi-imager …/os_customisation_formats.md](https://github.com/raspberrypi/rpi-imager/blob/main/doc/os_customisation_formats.md)
- Bookworm-Fallback: [Headless-Doku](https://www.raspberrypi.com/documentation/computers/configuration.html#headless), [zansara.dev, Jan 2024](https://www.zansara.dev/posts/2024-01-06-raspberrypi-headless-bookworm-wifi-config/)

**Vorgehen:**
1. Aktuelles Raspberry Pi OS (64-bit Lite, Trixie) herunterladen oder mit Imager flashen.
2. Entweder das `.img` / `.img.xz` vorbereiten oder die eingehängte Boot-Partition angeben.
3. `persona-installer prepare-boot --board rpi_hailo --image ~/Downloads/raspios.img.xz`
4. Mit Raspberry Pi Imager („Use custom“) flashen, einsetzen, starten.

#### Armbian Autoconfig (Radxa Dragon Q6A)

**Mechanismus:** `/root/.not_logged_in_yet` Preset-Datei

Armbian liest beim ersten Start die Datei `/root/.not_logged_in_yet` auf
der rootfs-Partition (ext4) und konfiguriert Benutzer, Netzwerk, Locale
und Hostname ohne interaktive Eingabe.

| Variable | Funktion |
|---|---|
| `PRESET_ROOT_PASSWORD` | root-Passwort |
| `PRESET_USER_NAME` | Benutzername |
| `PRESET_USER_PASSWORD` | Benutzerpasswort |
| `PRESET_HOSTNAME` | Hostname |
| `PRESET_NET_WIFI_ENABLED` | WiFi aktivieren |
| `PRESET_NET_WIFI_SSID` | WiFi-SSID |
| `PRESET_NET_WIFI_KEY` | WiFi-Passwort |
| `PRESET_NET_WIFI_COUNTRYCODE` | Ländercode (z.B. DE) |
| `PRESET_LOCALE` | Locale (z.B. de_DE.UTF-8) |
| `PRESET_TIMEZONE` | Zeitzone (z.B. Europe/Berlin) |

Format: `VARIABLE="Wert"` (bash-ähnlich), eine Variable pro Zeile.

**Quelle:** [docs.armbian.com/user-guide/autoconfig/](https://docs.armbian.com/user-guide/autoconfig/)

**Q6A: rootfs zugreifen (UFS-Flash)**

Der Q6A bootet von internem UFS-Flash. Die Preset-Datei muss
**vor dem Flashen** in das Image geschrieben werden:

```
Methode A – Automatisch (benötigt root/losetup):
  persona-installer prepare-boot --board q6a_armbian \
    --image ~/Downloads/armbian-q6a-ufs.img

Methode B – Manuell:
  sudo losetup --partscan --find --show armbian-q6a-ufs.img
  sudo mount /dev/loopXp2 /mnt/armbian-rootfs
  persona-installer prepare-boot --board q6a_armbian \
    --boot-path /mnt/armbian-rootfs
  sudo umount /mnt/armbian-rootfs && sudo losetup -d /dev/loopX
```

Dann das modifizierte Image mit **Armbian Imager + EDL** flashen:
- [docs.armbian.com – Writing the image](https://docs.armbian.com/getting-started/writing-the-image/)
- [docs.radxa.com/en/dragon/q6a/other-system/armbian](https://docs.radxa.com/en/dragon/q6a/other-system/armbian)

---

### Nutzungswege

#### Weg 1: install.sh (empfohlen)

```bash
# Vollständiger Ablauf (Steuerungsrechner):
./installer/install.sh \
  --board=rpi_hailo \
  --boot-path=/media/user/bootfs \
  --hostname=persona-shell \
  --password=meinpasswort \
  --wifi-ssid="MeinNetz" --wifi-password="WLAN-Pass" \
  --wait-host=192.168.1.50 \
  --ollama-model=qwen2.5:1.5b

# Gerät bereits erreichbar (boot prep überspringen):
./installer/install.sh --host=192.168.1.50 --board=rpi_hailo

# Direkt auf dem Gerät (Local Mode):
./installer/install.sh --mode=local

# Vollständig skriptgesteuert:
./installer/install.sh --mode=local --board=q6a_armbian \
  --ollama-model=qwen2.5:3b --non-interactive
```

**Ablauf im Control Mode (boot prep + Ansible):**
1. `prepare-boot` → cloud-init (Trixie), firstrun.sh (Bookworm) oder Armbian-Preset
2. Wartet auf SSH (`_wait_for_ssh`)
3. Führt Ansible-Playbook aus

**Mode-Erkennung:** Ohne `--mode`: ARM → `local`, x86 → `control`.
**Board-Erkennung:** Im Local Mode liest `/proc/device-tree/model`.

#### Weg 2: Interaktive CLI

```bash
cd installer/ && pip install -e . && persona-installer
```

Neuer Menüpunkt: **Boot-Medium vorbereiten / Prepare boot media**

```
── Boot-Medium / Boot media ──
  Boot-Medium vorbereiten / Prepare boot media  (SSH headless)

── KI-Stack / AI Stack ──
  KI-Stack installieren / Install AI voice stack
  ...
```

#### Weg 3: CLI-Befehl prepare-boot

```bash
# RPi Trixie – heruntergeladenes Image (root: losetup -P, sonst mtools):
persona-installer prepare-boot \
  --board rpi_hailo \
  --image ~/Downloads/raspios.img.xz \
  --hostname persona-shell \
  --username pi \
  --password geheim \
  --wifi-ssid "Heimnetz" --wifi-password "WLAN-Pass"

# RPi – bereits geflashte Karte, Bookworm-Fallback:
persona-installer prepare-boot \
  --board rpi_hailo \
  --boot-path /media/user/bootfs \
  --rpi-release bookworm \
  --hostname persona-shell --username pi --password geheim

# Armbian Q6A – .img auto-einbinden (benötigt root):
sudo persona-installer prepare-boot \
  --board q6a_armbian \
  --image ~/Downloads/armbian-q6a-ufs.img \
  --hostname persona-shell-q6a \
  --username ubuntu \
  --password geheim

# Armbian Q6A – rootfs manuell eingebunden:
persona-installer prepare-boot \
  --board q6a_armbian \
  --boot-path /mnt/armbian-rootfs \
  --hostname persona-shell-q6a \
  --username ubuntu --password geheim \
  --wifi-ssid "Heimnetz" --wifi-password "WLAN-Pass" \
  --non-interactive
```

---

### Hardware und Beschleunigung

| Board | LLM | STT | Wake Word | TTS |
|---|---|---|---|---|
| **RPi 5 + Hailo-10H** | hailo-ollama (Hailo) | hailo-apps Whisper-Base HEF (Hailo) | CPU | CPU |
| **Q6A (QCS6490)** | Ollama CPU (ARM NEON) | wyoming-faster-whisper CPU (QAIRT opt.) | CPU | CPU |

Weitere Details: siehe Ansible `group_vars/rpi_hailo.yml` und `group_vars/q6a_armbian.yml`.

---

### Testen und Linting

```bash
cd installer/
python -m pytest tests -v

cd installer/ansible/
ansible-playbook --syntax-check site.yml \
  -e "board=rpi_hailo stack_dir=/tmp/voice ollama_model=qwen2.5:1.5b \
      whisper_model=tiny-int8 piper_voice=de_DE-thorsten-low"

ansible-lint site.yml
bash -n install.sh
```

---

## English

### What is this?

The **Persona Shell Installer** sets up a local AI voice device.
It prepares the boot media for headless first boot, waits for SSH
availability, then provisions the AI stack via Ansible.

**Supported devices:**
- Raspberry Pi 5 + AI HAT+ 2 (Hailo-10H)
- Radxa Dragon Q6A (QCS6490 / 12 GB)

**Services after install:** wyoming-faster-whisper :10300, wyoming-piper :10200,
wyoming-openwakeword :10400, Ollama / hailo-ollama :11434.

Services run **natively as systemd units**. Each Wyoming service has its own venv at `/opt/persona-shell/<service>/venv`. No containers are installed, and no extra Ansible collections are required.

| Unit | pip package | Command |
|---|---|---|
| `wyoming-faster-whisper` | `wyoming-faster-whisper` | `--stt-library faster-whisper --model … --uri tcp://0.0.0.0:10300 --data-dir/--download-dir` |
| `wyoming-piper` | `wyoming-piper` (Python ≥ 3.10) | `--voice … --uri tcp://0.0.0.0:10200 --data-dir/--download-dir` |
| `wyoming-openwakeword` | `wyoming-openwakeword` | `--uri tcp://0.0.0.0:10400 --custom-model-dir` |
| `ollama` | official `install.sh` | upstream unit plus drop-in `OLLAMA_HOST=0.0.0.0:11434` |
| `hailo-ollama` | binary, when present | `OLLAMA_HOST=0.0.0.0:11434` (upstream default port is 8000) |

The system user is `persona` (`nologin`). Models and voices download into `/opt/persona-shell/<service>/data`.

**Python:** Trixie ships 3.13, which all three packages declare. `wyoming-piper` requires ≥ 3.10; classifiers stop at 3.13. If the system Python is outside 3.10–3.13 (for example 3.14 on a newer Ubuntu/Armbian), the role installs [uv](https://github.com/astral-sh/uv) and builds the venvs with CPython 3.12. No deadsnakes PPA.

**Hailo / QAIRT** stay native: `hailo-all` from apt, `hailo_apps` in a venv with `--system-site-packages`, and the QAIRT probe on the Q6A. If `hailo-ollama` is missing, the role starts stock Ollama. STT stays `wyoming-faster-whisper` on CPU until a Wyoming bridge for the Hailo HEF exists.

Logs: `journalctl -u wyoming-faster-whisper` (same for piper, openwakeword, ollama, hailo-ollama).

Sources: [OHF-Voice/wyoming-faster-whisper](https://github.com/OHF-Voice/wyoming-faster-whisper), [OHF-Voice/wyoming-piper](https://github.com/OHF-Voice/wyoming-piper), [rhasspy/wyoming-openwakeword](https://github.com/rhasspy/wyoming-openwakeword), [hailo_model_zoo_genai USAGE.rst](https://github.com/hailo-ai/hailo_model_zoo_genai/blob/main/docs/USAGE.rst).

Home Assistant runs on a separate PC; `custom_components/alice` is installed via HACS.

---

### Workflow overview

```
1. Flash boot media  (RPi Imager / Armbian Imager + EDL)
2. Prepare boot media  →  persona-installer prepare-boot
                          or install.sh (--boot-path / --image)
3. Boot the device  →  cloud-init (Trixie) / firstrun.sh (Bookworm) / Armbian autoconfig
4. SSH reachable  →  Ansible provisions the AI stack
```

---

### Boot media preparation

#### Raspberry Pi OS Trixie (Debian 13, Hailo-10H) — default

**Mechanism:** cloud-init NoCloud on the FAT32 boot partition, the same files Raspberry Pi Imager 2.x writes. The empty `ssh` file is always created as well.

Current images (released 24 November 2025) already contain `meta-data`, `network-config`, and `user-data`. `user-data` must start with `#cloud-config`.

| File | Purpose |
|---|---|
| `user-data` | Hostname, user (SHA-512 `passwd`), SSH key, locale, timezone, `enable_ssh: true` |
| `network-config` | Netplan v2, NetworkManager renderer; Ethernet DHCP and optional Wi-Fi |
| `meta-data` | `instance-id` and `local-hostname` so the NoCloud datasource runs |
| `ssh` | Empty file; SSH daemon on, on every path |

**Wi-Fi:** `regulatory-domain` and `access-points` under `wifis.wlan0`. `wpa_supplicant.conf` has not worked since Bookworm.

**Detection (`--rpi-release`, default `auto`):**

| Value | Behaviour |
|---|---|
| `auto` | `user-data` / `meta-data` / `network-config` on the boot partition → cloud-init. Otherwise, if `issue.txt` or `/etc/os-release` names Bookworm, Debian 12, or Trixie *without* those files (the 2025-10-01 image) → `firstrun.sh`. Unreadable media → cloud-init. |
| `trixie` | Always cloud-init |
| `bookworm` | Always `firstrun.sh` + `userconf.txt` + `cmdline.txt` hook |

**Image before flashing** (`--image file.img` or `.img.xz`):

- `.img.xz` is decompressed first (sibling file with `.xz` removed).
- As root: `losetup --find --show -P`, mount boot partition `p1`, write the files.
- Without root: `sfdisk -d` supplies the start sector, offset = start × sector size, then `mcopy -o -i image.img@@OFFSET`. Requires the `mtools` package.

`--boot-path` remains for an already flashed, mounted card.

**Sources:**
- Raspberry Pi, “Cloud-init on Raspberry Pi OS” (images of 24 Nov 2025):
  [raspberrypi.com/news/cloud-init-on-raspberry-pi-os](https://www.raspberrypi.com/news/cloud-init-on-raspberry-pi-os/)
- Imager formats (`systemd` vs `cloudinit-rpi`; Bookworm and Trixie 2025-10-01 = firstrun, current Trixie = cloud-init):
  [github.com/raspberrypi/rpi-imager …/os_customisation_formats.md](https://github.com/raspberrypi/rpi-imager/blob/main/doc/os_customisation_formats.md)
- Bookworm fallback: [headless docs](https://www.raspberrypi.com/documentation/computers/configuration.html#headless), [zansara.dev, Jan 2024](https://www.zansara.dev/posts/2024-01-06-raspberrypi-headless-bookworm-wifi-config/)

**Steps:**
1. Download current Raspberry Pi OS (64-bit Lite, Trixie), or flash it with Imager.
2. Prepare the `.img` / `.img.xz`, or point at the mounted boot partition.
3. `persona-installer prepare-boot --board rpi_hailo --image ~/Downloads/raspios.img.xz`
4. Flash with Raspberry Pi Imager (“Use custom”), insert, power on.

#### Armbian Autoconfig (Radxa Dragon Q6A)

**Mechanism:** `/root/.not_logged_in_yet` preset file

Armbian reads `/root/.not_logged_in_yet` on the rootfs partition (ext4)
at first boot and configures user, network, locale and hostname without
any interactive wizard.

Key `PRESET_*` variables (format: `VARIABLE="value"`):
`PRESET_ROOT_PASSWORD`, `PRESET_USER_NAME`, `PRESET_USER_PASSWORD`,
`PRESET_HOSTNAME`, `PRESET_NET_WIFI_ENABLED`, `PRESET_NET_WIFI_SSID`,
`PRESET_NET_WIFI_KEY`, `PRESET_NET_WIFI_COUNTRYCODE`,
`PRESET_LOCALE`, `PRESET_TIMEZONE`.

**Source:** [docs.armbian.com/user-guide/autoconfig/](https://docs.armbian.com/user-guide/autoconfig/)

**Q6A: accessing the rootfs (UFS flash)**

The Q6A boots from internal UFS flash. The preset file must be written
**before flashing**:

```bash
# Method A – auto-mount (requires root/losetup):
sudo persona-installer prepare-boot --board q6a_armbian \
  --image ~/Downloads/armbian-q6a-ufs.img

# Method B – manual mount:
sudo losetup --partscan --find --show armbian-q6a-ufs.img
sudo mount /dev/loopXp2 /mnt/armbian-rootfs
persona-installer prepare-boot --board q6a_armbian \
  --boot-path /mnt/armbian-rootfs
sudo umount /mnt/armbian-rootfs && sudo losetup -d /dev/loopX
```

Then flash the modified image with **Armbian Imager + EDL**:
- [docs.armbian.com – Writing the image](https://docs.armbian.com/getting-started/writing-the-image/)
- [docs.radxa.com/en/dragon/q6a/other-system/armbian](https://docs.radxa.com/en/dragon/q6a/other-system/armbian)

---

### Usage paths

#### Path 1: install.sh (recommended)

```bash
# Full flow (control machine):
./installer/install.sh \
  --board=rpi_hailo \
  --boot-path=/media/user/bootfs \
  --hostname=persona-shell \
  --password=mypassword \
  --wifi-ssid="MyNetwork" --wifi-password="WiFiPass" \
  --wait-host=192.168.1.50 \
  --ollama-model=qwen2.5:1.5b

# Device already reachable (skip boot prep):
./installer/install.sh --host=192.168.1.50 --board=rpi_hailo

# Local mode (run on the device):
./installer/install.sh --mode=local

# Fully non-interactive:
./installer/install.sh --mode=local --board=q6a_armbian \
  --ollama-model=qwen2.5:3b --non-interactive
```

**Control mode flow:** prepare-boot → wait for SSH → Ansible provision.

#### Path 2: Interactive CLI

```bash
cd installer/ && pip install -e . && persona-installer
```

New menu: **Prepare boot media** (SSH headless).

#### Path 3: prepare-boot command

```bash
# RPi Trixie – downloaded image (root: losetup -P, otherwise mtools):
persona-installer prepare-boot \
  --board rpi_hailo \
  --image ~/Downloads/raspios.img.xz \
  --hostname persona-shell \
  --username pi --password secret \
  --wifi-ssid "MyNet" --wifi-password "WiFiPass"

# RPi – already flashed card, Bookworm fallback:
persona-installer prepare-boot \
  --board rpi_hailo \
  --boot-path /media/user/bootfs \
  --rpi-release bookworm \
  --hostname persona-shell --username pi --password secret

# Armbian Q6A – auto-mount .img (requires root):
sudo persona-installer prepare-boot \
  --board q6a_armbian \
  --image ~/Downloads/armbian-q6a-ufs.img \
  --hostname persona-shell-q6a \
  --username ubuntu --password secret

# Non-interactive:
persona-installer prepare-boot \
  --board rpi_hailo --boot-path /mnt/boot \
  --hostname persona-shell --username pi \
  --password secret --non-interactive
```

---

### Hardware and acceleration

See `installer/ansible/group_vars/rpi_hailo.yml` and `q6a_armbian.yml` for full details.

| Board | LLM | STT | Wake word | TTS |
|---|---|---|---|---|
| **RPi 5 + Hailo-10H** | hailo-ollama (Hailo) | Whisper-Base HEF (Hailo) | CPU | CPU |
| **Q6A (QCS6490)** | Ollama CPU | wyoming-faster-whisper CPU | CPU | CPU |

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
```

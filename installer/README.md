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

Home Assistant läuft auf einem separaten PC; `custom_components/alice` wird per HACS installiert.

---

### Übersicht Nutzungswege

```
1. Boot-Medium flashen  (RPi Imager / Armbian Imager + EDL)
2. Boot-Medium vorbereiten  →  persona-installer prepare-boot
                              oder install.sh (--boot-path / --image)
3. Gerät starten  →  firstrun.sh / Armbian autoconfig läuft einmalig
4. SSH erreichbar  →  Ansible provisioniert den KI-Stack
```

---

### Boot-Medium-Vorbereitung

#### Raspberry Pi OS Bookworm (Hailo-10H)

**Mechanismus:** `firstrun.sh` + `cmdline.txt`-Hook + `ssh` + `userconf.txt`

Raspberry Pi OS Bookworm unterstützt folgende Dateien auf der FAT32
Boot-Partition (`bootfs`), die beim ersten Start automatisch ausgewertet werden:

| Datei | Zweck |
|---|---|
| `ssh` | Leere Datei; aktiviert den SSH-Daemon |
| `userconf.txt` | `benutzername:SHA-512-Hash`; erstellt den Benutzer |
| `firstrun.sh` | Setzt Hostname, WiFi, Locale, SSH-Key; löscht sich danach selbst |
| `cmdline.txt` | Ergänzt um `systemd.run=/boot/firmware/firstrun.sh …`; startet das Skript |

**WiFi:** `wpa_supplicant.conf` funktioniert seit Bookworm **nicht mehr**.
Bookworm nutzt NetworkManager. `firstrun.sh` schreibt beim ersten Start
eine `.nmconnection`-Datei nach `/etc/NetworkManager/system-connections/`.

**Passwort-Hash:** `openssl passwd -6` erzeugt den SHA-512-crypt-Hash für `userconf.txt`.

**Quellen:**
- RPi offizielle Headless-Doku (Bookworm):
  [raspberrypi.com/documentation/.../headless](https://www.raspberrypi.com/documentation/computers/configuration.html#headless)
- Sara Zan Blog (Jan 2024) – firstrun.sh + NetworkManager reverse-engineered:
  [zansara.dev/posts/2024-01-06-raspberrypi-headless-bookworm-wifi-config](https://www.zansara.dev/posts/2024-01-06-raspberrypi-headless-bookworm-wifi-config/)
- RPi Imager Source (cmdline.txt-Hook-Mechanismus):
  [github.com/raspberrypi/rpi-imager](https://github.com/raspberrypi/rpi-imager)

**Vorgehen:**
1. Raspberry Pi OS Bookworm 64-bit Lite mit **Raspberry Pi Imager** auf SD-Karte flashen.
2. SD-Karte eingebunden lassen (Boot-Partition).
3. `persona-installer prepare-boot --board rpi_hailo --boot-path /media/user/bootfs`
4. SD-Karte auswerfen, in Pi einsetzen, starten.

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
1. `prepare-boot` → schreibt firstrun.sh / Armbian Preset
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
# RPi – Boot-Partition eingebunden:
persona-installer prepare-boot \
  --board rpi_hailo \
  --boot-path /media/user/bootfs \
  --hostname persona-shell \
  --username pi \
  --password geheim \
  --wifi-ssid "Heimnetz" --wifi-password "WLAN-Pass"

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

Home Assistant runs on a separate PC; `custom_components/alice` is installed via HACS.

---

### Workflow overview

```
1. Flash boot media  (RPi Imager / Armbian Imager + EDL)
2. Prepare boot media  →  persona-installer prepare-boot
                          or install.sh (--boot-path / --image)
3. Boot the device  →  firstrun.sh / Armbian autoconfig runs once
4. SSH reachable  →  Ansible provisions the AI stack
```

---

### Boot media preparation

#### Raspberry Pi OS Bookworm (Hailo-10H)

**Mechanism:** `firstrun.sh` + `cmdline.txt` hook + `ssh` + `userconf.txt`

RPi OS Bookworm reads these files from the FAT32 boot partition (`bootfs`)
at first boot:

| File | Purpose |
|---|---|
| `ssh` | Empty file; enables the SSH daemon |
| `userconf.txt` | `username:SHA-512-hash`; creates the user account |
| `firstrun.sh` | Sets hostname, WiFi, locale, SSH key; deletes itself |
| `cmdline.txt` | Appended with `systemd.run=/boot/firmware/firstrun.sh …` |

**WiFi:** `wpa_supplicant.conf` **no longer works** in Bookworm.
Bookworm uses NetworkManager. `firstrun.sh` writes a `.nmconnection`
file to `/etc/NetworkManager/system-connections/` on first boot.

**Password hash:** `openssl passwd -6` generates the SHA-512 crypt hash for `userconf.txt`.

**Sources:**
- RPi official headless docs (Bookworm):
  [raspberrypi.com/documentation/.../headless](https://www.raspberrypi.com/documentation/computers/configuration.html#headless)
- Sara Zan blog (Jan 2024) – firstrun.sh + NetworkManager reverse-engineered:
  [zansara.dev/posts/2024-01-06-raspberrypi-headless-bookworm-wifi-config](https://www.zansara.dev/posts/2024-01-06-raspberrypi-headless-bookworm-wifi-config/)
- RPi Imager source (cmdline.txt hook mechanism):
  [github.com/raspberrypi/rpi-imager](https://github.com/raspberrypi/rpi-imager)

**Steps:**
1. Flash Raspberry Pi OS Bookworm 64-bit Lite with **Raspberry Pi Imager** to SD card.
2. Keep the SD card mounted (boot partition).
3. `persona-installer prepare-boot --board rpi_hailo --boot-path /media/user/bootfs`
4. Eject SD card, insert in Pi, power on.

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
# RPi – boot partition mounted:
persona-installer prepare-boot \
  --board rpi_hailo \
  --boot-path /media/user/bootfs \
  --hostname persona-shell \
  --username pi --password secret \
  --wifi-ssid "MyNet" --wifi-password "WiFiPass"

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

# Watchman

Watchman ist eine Home-Assistant-Custom-Integration und Persona-Shell-Erweiterung.
Sie implementiert den konfigurierbaren **Watchman-Modus** (Sicherheitsroutine) aus dem [Persona-Shell-Design](../../docs/superpowers/specs/2026-06-10-alice-ha-personality-platform-design.md).

Früher hieß diese Erweiterung *Containment Alarm Skill* ("Containment" bleibt das Synonym, das die Queen-Personas Alice, The Queen und White Queen in ihren Sätzen verwenden).

Das Paket ist bewusst eigenständig, damit es später in ein eigenes Repository ausgelagert und über HACS unabhängig von der Persona-Shell-Basisintegration installiert werden kann.

## Funktionen

- **Sicherheitsstufen**: Grün, Gelb und Rot
- **Watchman-Aktivierung** mit Erkennung offener Kontaktsensoren und Warnungsablauf
- **Alarm bei Kontaktöffnung** während der Watchman-Modus aktiv ist
- **Sprach-PIN-Bestätigung** mit Hash-Speicher, 6-Sekunden-Fenster und 3 Versuchen
- **Vertrauenswürdige Deaktivierung** über konfigurierte NFC-Tags und Smart-Lock-Ereignisse
- **Akustische Alarmlimits** mit Pausenzyklen und einem 10-Minuten-Hartstopp
- **Erweiterungs-Manifest** (`alice_extension.json`) für Satz-, Talks-, Dienst- und Entitäts-Registrierung
- **Sprachterminologie** (Resident-Evil-Hommage) in den Satzpaketen – kein direktes Markenmaterial
- **Neun Sprachen**: Deutsch, Englisch, Französisch, Italienisch, Spanisch, Chinesisch, Japanisch, Koreanisch und Portugiesisch

## Sicherheitshinweis

Der Watchman-Modus ist eine konfigurierbare Home-Assistant-Sicherheitsroutine. Er führt kein unsicheres physisches Einschließen durch. Externe Sirenen sind standardmäßig deaktiviert und müssen ausdrücklich konfiguriert werden.

## Voraussetzungen

- Home Assistant 2024.6 oder neuer
- Optional: Persona-Shell-Basisintegration (`custom_components/alice`) für einheitliches Assist-Routing

## Installation

### HACS

1. Dieses Repository als benutzerdefinierte HACS-Integration hinzufügen.
2. **Watchman** installieren.
3. Home Assistant neu starten.
4. Die Integration unter **Einstellungen → Geräte & Dienste** hinzufügen.

### Manuell

`custom_components/alice_containment_alarm` in das Home-Assistant-`custom_components`-Verzeichnis kopieren und Home Assistant neu starten.

## Konfiguration

Während der Einrichtung können folgende Optionen festgelegt werden:

- Überwachte Tür-/Fensterkontaktsensoren
- Warn- und Alarm-Mediaplayer
- Optionale externe Alarmausgaben (`switch`, `siren`, `script`, `alarm_control_panel`)
- Warn- und Alarmvolumen
- Sprach-PIN aktivieren/deaktivieren
- Vertrauenswürdige NFC-Tags und Smart Locks

PIN über den Dienst setzen:

```yaml
service: alice_containment_alarm.set_pin
data:
  pin: "1234"
```

## Dienste

| Dienst | Beschreibung |
| --- | --- |
| `alice_containment_alarm.enable_containment_mode` | Aktiviert den Watchman-Modus |
| `alice_containment_alarm.disable_containment_mode` | Deaktiviert den Watchman-Modus |
| `alice_containment_alarm.acknowledge_alarm` | Bestätigt einen aktiven Alarm mit PIN |
| `alice_containment_alarm.set_pin` | Speichert einen gehashten Alarm-PIN |

> Hinweis: Die Dienstnamen (`enable_containment_mode`, `disable_containment_mode`) wurden für Abwärtskompatibilität beibehalten. Bestehende Automationen funktionieren weiterhin ohne Änderung. Eine Migration auf zukünftige `watchman.*`-Dienstnamen ist für einen späteren Major-Release geplant.

## Entitäten

| Entität | Beschreibung |
| --- | --- |
| `binary_sensor.*_containment_mode` | Ob der Watchman-Modus aktiv ist |
| `sensor.*_security_level` | Aktuelle Sicherheitsstufe (`green`, `yellow`, `red`) |
| `sensor.*_open_contacts` | Anzahl und Liste offener überwachter Kontakte |
| `button.*_enable_containment_mode` | Watchman-Modus aktivieren |
| `button.*_disable_containment_mode` | Watchman-Modus deaktivieren |
| `button.*_test_alarm_output` | Kurzer Alarmausgangstest |

> Hinweis: Entitäts-IDs und HA-Domain (`alice_containment_alarm`) wurden für Abwärtskompatibilität beibehalten. Bestehende Dashboards und Automationen funktionieren weiterhin.

## Persona-Shell-Integration

Wenn die Persona-Shell-Basisintegration installiert ist, erkennt sie diese Erweiterung über `alice_extension.json` und kann:

- Watchman-Intents und -Handler registrieren
- `sentences/de.yaml` und `sentences/en.yaml` in benutzerdefinierte Speech-to-Phrase-Exporte einbinden
- `talks/de.yaml` und `talks/en.yaml` für Persona-Antworten nutzen

## Sprachterminologie

Die Sprachpakete verwenden eine Hommage an die Facility-Lockdown-Terminologie aus Resident-Evil-Lokalisierungen, ohne geschützten Dialog zu kopieren. Queen-Personas (Alice, The Queen, White Queen) dürfen "Containment" als Synonym für Watchman verwenden; Takoma und zukünftige nicht-Queen-Personas sagen Watchman.

| Sprache | Primärer Begriff | RE-Kontext |
| --- | --- | --- |
| de | Sperrmodus / Sperrprotokoll | Hive abriegeln, versiegelte Anlage |
| en | Containment protocol | Seal the facility, Hive lockdown |
| fr | Protocole de confinement | Installation scellée |
| it | Protocollo di contenimento / Blocco | Struttura sigillata |
| es | Protocolo de contención | Bloqueo de la colmena |
| zh | 封锁协议 | 封锁设施 / 封锁蜂巢 |
| ja | 封鎖プロトコル | 施設封鎖 / ハイブ封鎖 |
| ko | 봉쇄 프로토콜 | 시설 봉쇄 / 하이브 봉쇄 |
| pt | Protocolo de contenção | Bloqueio da colmeia |

## Entwicklung

Unit-Tests vom Repository-Wurzelverzeichnis ausführen:

```bash
python -m pytest watchman/tests -q
```

Erweiterungs-Manifest validieren:

```bash
python -c "import json; json.load(open('watchman/custom_components/alice_containment_alarm/alice_extension.json'))"
```

## Eigenständiges Repository

Dieser Ordner ist bewusst eigenständig:

- `custom_components/alice_containment_alarm/`
- `hacs.json`
- `SKILL.md`
- `README.md`
- `LICENSE`

Für eine Veröffentlichung als eigenes Repository den Ordnerinhalt in ein neues Git-Repository-Wurzelverzeichnis verschieben und `custom_components/` dort auf der obersten Ebene behalten.

## Lizenz

GPL-3.0-or-later. Siehe [LICENSE](LICENSE).

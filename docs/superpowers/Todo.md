# Persona Shell HA: Roadmap

> Einzige Quelle für Projektrichtung und Aufgaben. Der MVP-Plan M0 bis M5 steht oben, die ältere Phasen-Roadmap steht unverändert darunter als Backlog.
> Details zu Personas, Watchman, Auslieferung und Agenten-Modus: [`specs/persona-shell-personas.md`](specs/persona-shell-personas.md).

## MVP-Plan (Stand 28.11.2026)

Aufbau: Home Assistant läuft mit Supervisor auf einem eigenen PC. Der Radxa Dragon Q6A (12 GB) betreibt nur den KI-Stack (LLM, STT, TTS, Vision). Persona Shell wird als Integration über HACS ausgeliefert und erscheint als Gesprächsagent (Ollama mit "Befehle lokal bevorzugen"). Grundregel: Jede Funktion funktioniert mit jeder Persona; eine Persona ist nur ein Prompt plus Satzpaket.

**Modellwahl (festgelegt):** Gespräch: Qwen2.5 1.5B. Agenten-Modus (M5): Qwen2.5 3B. Feste Satzvorlagen/Fallback: Qwen2.5 0.5B. STT: Whisper Small. Parakeet und Gemma werden nicht eingesetzt.

M1, M2 und M4 sind ein Vorschlag zur Aufteilung, M0, M3 und M5 sind abgestimmt.

- [ ] **M0: Fundament.** Roadmap wiederherstellen, CI anlegen (Tests, hassfest, HACS-Validierung), Persona-Spec ins Repo, Entwurfs-PR #4 schließen
- [ ] **M1: Gesprächsagent.** Persona Shell als Ollama-Gesprächsagent, Prompt-Vorlage "Du bist {persona_name}, ...", Alice (`redqueen`) als Standard, lokale Befehle zuerst → [Plan](plans/m1-persona-shell.md) *(Vorschlag)*
- [ ] **M2: Charakter.** Stimmungsmodul aus HA-Ereignissen (etwa fünf Launen), Gedächtnis (Namen, Vorlieben, Gespräche, Termine) – gemerkte Fakten in SQLite mit Volltextsuche (FTS5), eigene Dokumente als Markdown-Dateien im HA-Konfigordner (`config/persona_shell/knowledge/`), Embedding-Suche erst bei Bedarf; Spitzname bei der Einrichtung
- [ ] **M3: Ausfallsicherheit.** Fallback-Kette ohne LLM mit Persona-Vorlagen, wenn der Q6A nicht erreichbar ist
- [ ] **M4: Ungefragtes Reden und Watchman.** Stufen Aus, Wichtig, Gesprächig mit Ruhezeit; Containment heißt als Funktion Watchman ("Containment" bleibt Synonym der Queen-Personas)
- [ ] **M5: Agenten-Modus (nach dem MVP).** Leichter Agent mit Qwen2.5 3B, kurzem Kontext, festem Werkzeugset (Termine und Erinnerungen, Gedächtnis + Wissensdatenbank, HA-Szenen und Automationen, Watchman), höchstens zwei bis drei Schritte, Bestätigung vor Schlössern, Alarm und Herd
  - **Policy-Schicht vor jedem Tool-Aufruf** (angelehnt an OpenClaw): Das LLM schlägt einen Aufruf nur vor. Fester Python-Code prüft ihn deterministisch gegen Erlaubtliste oder Profil (zum Beispiel Geräte-Labor-Profile) und kann blockieren, Parameter ablehnen oder eine Nutzerbestätigung verlangen. Modi pro Tool: verbieten, erlaubt, nachfragen. Aktive Angriffe bleiben ausgeschlossen. Pro Sitzung läuft nur ein Durchgang gleichzeitig (Warteschlange), damit Sprach- und Agenten-Durchgang nicht um RAM konkurrieren.
  - **Gedächtnis-Schichten:** Kleines Nutzerprofil und wenige Kernfakten stehen immer im Prompt. Alles weitere (Tagesnotizen, Dokumente) kommt nur per Suche über SQLite FTS5 in den Kontext. Kein LLM-Heartbeat im Takt: Home-Assistant-Automationen entscheiden deterministisch, ob etwas los ist, und wecken das LLM erst dann.

Danach: Persona-Packs `thequeen` (monoton, roboterhaft), `whitequeen` (einfühlsam, freundlich) und `takoma` (freundlich, verspielt, nachdenklich, loyal, begeistert; Charakter ist in der Spec festgehalten). Hermes-Agent bleibt gestrichen. OpenClaw ist kein eigener Agent von Persona Shell; eine optionale, externe MCP-Brücke steht unter Erweiterbarkeit.

**Erweiterbarkeit** *(Vorschlag)*

- **Persona-Packs:** Ordner mit Prompt-Template und Satzpaket, über HACS oder lokalen Pfad installierbar. Nutzer können eigene Personas einwerfen, ohne den Kern zu berühren; das Pack-Format entspricht dem in der Spec beschriebenen Schema (`persona.json`, `sentences/<lang>.yaml`, `talks/<lang>.yaml`).
- **Skill-Packs:** Eigener Skill-Pack-Loader in der Integration `persona_shell`. Der [HA Marketplace](https://next.home-assistant.io/integrations/marketplace/) installiert nur Integrationen, Dashboards, Themes und Templates, keine Apps und keine freien Python-Pakete; ein Pack als eigene Integration wäre zu schwer. HA-Apps (frühere Add-ons) sind Supervisor-Container auf dem HA-PC und für einen Intent-Handler zu groß, sie bleiben separaten Diensten vorbehalten. Der Q6A läuft ohne Home Assistant und stellt nur KI-Dienste, keinen Skill-Store. Persona Shell selbst bleibt die Marketplace-Integration. Ablage: offizielle Packs werden mit der Integration ausgeliefert, Nutzer-Packs liegen unter `config/persona_shell/skills/`, optional Installation per GitHub-URL. Jedes Pack hat `SKILL.md` mit Frontmatter inklusive deklarierter Tools; die Policy-Schicht (M5) prüft nur diese deklarierten Tools.
  - *Mindest-Layout:* `SKILL.md` (Frontmatter: `name`, `version`, `tools`, `requires_online`); `__init__.py` oder `handler.py` mit fester Schnittstelle; `sentences/<sprache>.yaml` (HA-Intent-Sätze); `talks/<persona oder default>.yaml` (Antwortsätze, personenfähig); optional `config_schema`.
  - *Zuordnung Project Alice → Persona Shell:* `AliceSkill`-Klasse → Skill-Pack-Handler; `@IntentHandler` → HA-Intent; `dialogTemplate` → `sentences`-YAML; Talks → Persona-Satzpakete; Skill-Config → Optionen im Config-Flow; Widgets → HA-Dashboard-Karten (nicht portieren).
  - *Portierliste* aus [ProjectAliceSkills](https://github.com/project-alice-assistant/ProjectAliceSkills) (Katalog mit 53 Skills als Submodule, GPLv3). Code, Talks und Dialogvorlagen werden nicht übernommen, nur die Ideen neu geschrieben. Rund 20 entfallen, weil Home Assistant sie schon kann (zum Beispiel Hue, Zigbee2Mqtt, Wetter, Einkaufsliste, Telegram). 11 Satellit-, UI- und GPIO-Skills entfallen, 3 Alice-Kern-Skills entfallen. Zuerst neu schreiben: Userfacts (passt zur Wissensdatenbank), Reminder (über HA-Timer, Kalender, Todo), Calculator und UnitConverter inklusive Ofentemperatur (deterministisch rechnen statt LLM), Minigames inklusive Schere-Stein-Papier, DateDayTimeYear, Speller. Optional online: Wikipedia. Zusätzlich ein eigenes Haussteuerungs-Pack über HA-Entitäten, nicht der Alice-HomeAssistant-Skill.
- **Home-Assistant-Apps:** Nur dort einsetzen, wo ein eigener Dienst auf dem HA-PC nötig ist – zum Beispiel eine Oberfläche zum Pflegen der Wissensdatenbank. Die KI-Dienste (LLM, STT, TTS, Vision) auf dem Q6A bleiben Netzwerkdienste und werden nicht als HA-Apps installiert.
- **Skill-Pack „Geräte-Labor"** *(Vorschlag, nach M5)* – Sprachschnittstelle über den Agenten-Modus für Netzwerk- und Geräteanalyse. Begründung für die Einschränkungen: das 3B-Modell ist zu unzuverlässig für autonome riskante Aktionen.
  - *Untersuchen (frei, nur lesend):* feste Werkzeugliste – `lsusb`, `dmesg`, `adb devices`, `fastboot devices`, Portscan + Diensterkennung im eigenen lokalen Netz (z. B. `nmap`). Persona fasst das Ergebnis in einem Satz zusammen.
  - *Flashen (nur mit ausdrücklicher Bestätigung):* Agent wählt ausschließlich aus vom Nutzer hinterlegten, geprüften Flash-Profilen (z. B. festes `fastboot flash`-Set). Das Modell wählt nie frei Partitionen oder Images.
  - *Pentesten (nur eigene Geräte/eigenes Netz):* Standard passiv/lesend – Portscan, Diensterkennung, offene Freigaben, Standardpasswort-Prüfung aus Liste. Aktive Angriffe (Exploits, Deauth, Fuzzing) sind **nicht** in der Werkzeugliste des Agenten, sondern als getrennte, manuell gestartete Skripte außerhalb von Persona Shell.
- **Optionale MCP-Brücke zu OpenClaw (extern):** Standardmäßig aus, abschaltbar. Richtung: OpenClaw ist MCP-Client und nutzt den MCP-Server von Home Assistant. Persona Shell ruft OpenClaw nicht selbst auf; OpenClaw bietet laut Doku keinen eigenen MCP-Server, dafür wäre eine eigene Brücke nötig. Nutzen: Erreichbarkeit über Messenger und ein großes Modell für schwere Aufgaben. Einschränkungen: bricht das Offline-Prinzip, sobald ein Cloud-Modell verwendet wird; nur eine schmale freigegebene Tool-Liste, Watchman und Geräte-Labor sind ausdrücklich ausgeschlossen. Quellen: [Architektur](https://docs.openclaw.ai/architecture), [Exec-Approvals](https://docs.openclaw.ai/tools/exec-approvals).

Hinweis zum Backlog: Der Name `facility_protocol` in der alten Roadmap ist durch Watchman ersetzt. Der Ordner `Containment Alarm Skill/` wurde in `watchman/` umbenannt, die HA-Domain in `persona_shell_watchman` (vorher `alice_containment_alarm`). Die Persona-Shell-Umbenennung der Docs (README, `skills/README.md`) liegt im Branch `cursor/persona-shell-branding-spec-f8e3` und ist auf `master` noch nicht übernommen; die Phase-0-Haken unten beziehen sich auf diesen Branch.

---

# Backlog (frühere Roadmap)

> For agentic workers: REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (- [ ]) syntax for tracking.
> Single source of truth for project direction and implementation tasks.  
> Formerly *Project Alice*. Repo target: **Persona-Shell-HA**.

## Vision

**Persona Shell** is a modular voice personality platform for Home Assistant.

*The Persona Shell is a modular voice personality platform. Load a persona from any sci-fi universe — each pack brings its own voice, mood, and style. The shell stays the same; the personality changes.*

| Axis | What it is | Examples |
|---|---|---|
| **Persona** | Voice, mood, sentences, talks | `redqueen` (Alice), `takoma` |
| **Extension** | Optional features, logic, extension sentences | `watchman` (`persona_shell_watchman`) |

Personas and extensions are **independent**. Extensions activate automatically when installed via HACS.

## Resolved decisions

| Topic | Decision |
|---|---|
| Repo | **Persona-Shell-HA** (manual GitHub rename + description) |
| Alice | Same persona as **Red Queen** — `persona_id: redqueen`; "Hey Alice" = wakeword alias |
| Fresh install | **Persona picker** in config flow |
| Conversation | **One** `conversation` entity; persona switch per device |
| Per-device persona | **Satellite attribute** + **area config** |
| Wakewords | **Per persona pack** (e.g. Hey Alice, Hey Red Queen, Hey Takoma) |
| Extension naming | **Extension** only |
| Extension activation | **Auto-enable on HACS install** |
| Sentence paths | `sentences/<persona_id>/<lang>.yaml` |
| STT export | **Active persona only** + enabled extension sentences |
| Containment talks | Spoken with **active persona voice** (persona talk templates, not extension defaults) |
| Security / containment entities | **Extension** owns state; base exposes **mirror/shim** entities for stable automations |

## Architecture (short)

```text
Persona Shell
├── Persona Pack (1 pack = 1 persona)
│   sentences/<persona_id>/<lang>.yaml
│   talks/<persona_id>/<lang>.yaml
│   wakeword/ (optional)
├── Extension (HACS install → auto-enabled)
│   custom_components/<extension_id>/
└── One conversation entity + per-satellite/area persona override
```

**Export:** `base + sentences/<active_persona>/<lang> + Σ(extension sentences)`

## Catalog

See [☂ Persona Shell Umbrella](../../skills/README.md).

---

## Phase 0 — Branding & docs

- [x] Persona Shell branding direction
- [x] Consolidate roadmap into this file
- [x] Rename umbrella catalog
- [x] Update README umbrella + roadmap links
- [x] Watchman-Erweiterung in `watchman/` umbenannt und README aktualisiert

## Phase 1 — Scaffold (done)

- [x] Native Home Assistant port (not Alice bridge)
- [x] HACS scaffold `custom_components/alice` + `hacs.json`
- [x] Conversation agent skeleton
- [x] RedQueen mood/persona state model (incl. `amorous`)
- [x] User Memory (roles, titles, voice/style, relationship)
- [x] Extension registry (discovery + sentence path collection for **extensions**)
- [x] Containment-Erweiterung extrahiert (jetzt `watchman/`)
- [x] Containment state machine (initial)
- [x] `sensor.alice_status` (Idle, STT, Thinking, TTS)
- [x] Unit tests: RedQueen, user memory, conversation phrases, containment

## Phase 2 — Core personality

- [ ] Talk/Persona engine with template fallback
- [ ] Talk paths: `talks/<persona_id>/<lang>.yaml`
- [ ] Select responses by language, mood, situation, user, **active persona**
- [ ] Optional LLM adapter with deterministic fallback
- [ ] Ambient chatter scheduler (quiet hours, daily limits, per-user toggle)

## Phase 3 — Persona Shell runtime

- [ ] Config flow: **persona picker** on first install
- [ ] `persona_shell_extension.json` alias for `alice_extension.json`
- [ ] Persona pack loader + `persona.json` validation:
  - Discover installed persona packs (HACS / configured paths)
  - Validate manifest: `id`, `type: persona_pack`, languages, `persona_shell_min_version`
  - Load `sentences/<persona_id>/<lang>.yaml` and `talks/<persona_id>/<lang>.yaml` for installed packs
  - Track enabled vs installed packs; wire `reload_packs` service
- [ ] Sentence export: write `/config/custom_sentences/<lang>/persona_shell.yaml` — **active persona only** + enabled extension sentences
- [ ] Sentence conflict detection + repair issues (duplicate intents, incompatible pack versions)
- [ ] Service `set_active_persona` (default / satellite attribute / area)
- [ ] Per-satellite persona attribute on voice satellites
- [ ] Area-based persona config
- [ ] **Extensions auto-enable on HACS install**
- [ ] Containment talks routed through **active persona** talk engine

## Phase 4 — Security & containment (extension + base)

- [x] Extension-Entitäten: `sensor.*_security_level`, `binary_sensor.*_watchman_mode`, offene Kontakte (Domain `persona_shell_watchman`)
- [ ] **Mirror/shim** on base integration when `persona_shell_watchman` extension is installed (extension remains source of truth):
  - `sensor.persona_shell_security_level` ← mirrors extension security level (`green` / `yellow` / `red`)
  - `binary_sensor.persona_shell_watchman_mode` ← mirrors extension watchman active state
  - `unavailable` when extension not installed; subscribe to extension state changes (no duplicate logic)
  - Legacy shim during migration: `sensor.alice_security_level`, `binary_sensor.alice_watchman_mode`
- [ ] Base integration reads mirrored state for persona talks / automations
- [ ] Voice PIN flow: announcement, 6s window, 3 attempts
- [ ] Acoustic alarm cycle: tone → 30s pause → repeat; **10 min max** acoustic output, then stop tones/sirens while **silent alerts stay active** (notifications, logbook, dashboard, optional TTS)
- [ ] External siren/switch outputs (optional, hard shutdown)
- [ ] Warning/alarm tone and volume selection
- [ ] NFC tag + smart lock deactivation listeners
- [ ] Extension-Katalog-ID ist bereits `watchman` (Domain `persona_shell_watchman`); Domain-Shim bei Bedarf ergänzen

## Phase 5 — Automation builder

Voice-to-automation draft flow (not implemented). Partial groundwork exists in User Memory role checks (`can_create_global_automations`).

- [ ] Automation draft flow from voice
- [ ] **Parse common German/English automation phrases** (deterministic patterns first; optional LLM for complex phrasing)
  - e.g. triggers (door opens, at sunset), conditions (dark, someone home), actions (turn on light)
- [ ] Entity resolver + clarification on ambiguity
- [ ] Draft store for multi-turn follow-up
- [ ] Summary + confirmation before save
- [ ] Role-based validation (Kids, Operator, Administrator, Commander)
- [ ] Generated automation alias prefix: `Persona Shell -` (legacy: `Alice -`)

## Phase 6 — Wakewords & ecosystem

- [ ] Wakeword distribution docs + pack layout per persona
- [ ] `redqueen` pack: Hey Alice + Hey Red Queen models
- [ ] `takoma` pack: Hey Takoma model
- [ ] Community persona pack template repo
- [ ] Community extension template repo
- [ ] Diagnostics/repairs: missing wakeword, sentence export, extension conflicts

## Phase 7 — Domain migration (major release)

- [ ] New domain `persona_shell` + migration from `alice`
- [ ] Entity renames (`conversation.persona_shell`, …)
- [ ] Deprecation shim for one major release
- [ ] HACS metadata update

## Phase 8 — Tests & quality

- [ ] Talk engine tests
- [ ] LLM fallback tests
- [ ] Persona export tests (active persona only)
- [ ] Per-device persona resolution tests
- [ ] Containment + persona talk routing tests
- [ ] Security/containment mirror entity tests (available/unavailable, state sync from extension)
- [ ] Automation builder permission tests
- [ ] Automation phrase parser tests (DE/EN common patterns)
- [ ] Pack/extension conflict tests
- [ ] HACS/manifest validation

---

## Guardrails

- Build in `custom_components/alice` (until domain migration) and active metadata/docs only
- No copyrighted quotes, logos, or franchise "official edition" framing
- No clear-text PIN storage; acoustic alarm hard-limited to 10 minutes, then silent alerts only
- Extensions and external sirens off by default where safety-critical (except: **auto-enable extension on HACS install** per product decision — containment still requires explicit entity/output config)

## Legacy mapping

| Old | New |
|---|---|
| Project Alice | Persona Shell HA |
| Alice (character) | Persona `redqueen` (display: Red Queen / Alice) |
| Alice Extension | Extension |
| Alice Pack | Persona Pack (one persona each) |
| ☂ Alice Umbrella | ☂ Persona Shell Umbrella |

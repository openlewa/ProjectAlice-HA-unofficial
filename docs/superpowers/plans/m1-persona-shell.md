# M1: Persona Shell als Gesprächsagent – Implementierungsplan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Ziel:** Persona Shell als Ollama-Gesprächsagent in Home Assistant; Prompt-Vorlage "Du bist {persona_name}, ...", Alice (`redqueen`) als Standard, Persona-Auswahl und Spitzname im Setup.

**Architektur:** Die bestehende Integration (`custom_components/alice`) wird erweitert. Der Gesprächsagent heißt in HA "Persona Shell". Eine Persona ist ein Prompt-Template plus Satzpaket; für M1 werden nur die Prompt-Templates geliefert, Satzpakete kommen nach dem MVP. Die Watchman-Erweiterung (`watchman/`, Domain `persona_shell_watchman`) ist bereits umbenannt. Sprachmodell: **Qwen2.5 1.5B** (Gespräch), **Qwen2.5 3B** (Agenten-Modus M5). M5 selbst (Policy-Schicht vor Tool-Aufrufen, Gedächtnis-Schichten, kein LLM-Heartbeat) steht in [`../Todo.md`](../Todo.md) und in der Persona-Spec; dieser Plan setzt es nicht um.

**Technologie:** Python 3.12+, Home Assistant custom integration, HACS, pytest. LLM-Backend: **Qwen2.5 1.5B** via Ollama (Gespräch); **Qwen2.5 3B** für Agenten-Modus (M5). STT: Whisper Small. Parakeet und Gemma werden nicht eingesetzt.

## Globale Einschränkungen

- Domain bleibt `alice` bis zur Domain-Migration (Phase 7 der Roadmap)
- Keine Implementierung von Satzpaketen oder Talk-Engine in M1
- Takoma (`takoma`) erscheint im Config-Flow-Picker mit dem Zusatz "(Vorschau)" und ist wählbar, aber das Satzpaket kommt nach dem MVP
- Spitzname ist Pflichtfeld (kein Leerstring erlaubt)
- Jede Funktion (Watchman, Gedächtnis, Stimmungsmodul) muss mit jeder Persona funktionieren
- Tests: pytest, keine Home-Assistant-Instanz nötig (Stubs wie bisher)

---

## Dateiübersicht

| Datei | Aktion | Zweck |
| --- | --- | --- |
| `custom_components/alice/const.py` | ändern | `CONF_NICKNAME`, `PERSONAS`-Dict (id → Anzeigename), `DEFAULT_NICKNAME` |
| `custom_components/alice/persona.py` | neu | Persona-Prompt-Templates und Hilfsfunktion `build_system_prompt()` |
| `custom_components/alice/config_flow.py` | ändern | Persona-Picker und Spitzname-Feld im Setup-Schritt; Options-Flow für spätere Änderung |
| `custom_components/alice/conversation.py` | ändern | Entitätsname "Persona Shell", Geräte-Name "Persona Shell"; Systemprompt in `async_process` einsetzen |
| `custom_components/alice/__init__.py` | ändern | Spitzname aus Config-Entry lesen und im Runtime-Dict bereitstellen |
| `custom_components/alice/redqueen.py` | ändern | `nickname: str`-Feld in `RedQueenState` |
| `tests/test_persona.py` | neu | `build_system_prompt()` für alle vier Personas testen |
| `tests/test_config_flow.py` | neu | Persona-Picker und Spitzname im Config- und Options-Flow testen (mit HA-Stubs) |

---

## Aufgaben

### Aufgabe 1: Konstanten erweitern

**Dateien:**
- Ändern: `custom_components/alice/const.py`

Neue Konstanten in `const.py`:

```python
CONF_NICKNAME = "nickname"
DEFAULT_NICKNAME = "Operator"

PERSONAS: dict[str, str] = {
    "redqueen":   "Alice",
    "thequeen":   "The Queen",
    "whitequeen": "White Queen",
    "takoma":     "Takoma (Vorschau)",
}
# Takoma ist nach dem MVP für Satzpakete; der Prompt-Template läuft aber schon in M1
```

- [ ] Konstanten eintragen
- [ ] `python3 -m pytest tests -q` – alle Tests grün
- [ ] Commit: `feat(alice): CONF_NICKNAME und PERSONAS-Konstanten`

---

### Aufgabe 2: `persona.py` – Prompt-Templates

**Dateien:**
- Neu: `custom_components/alice/persona.py`

```python
"""Persona-Prompt-Templates für Persona Shell."""

from __future__ import annotations

PERSONA_PROMPTS: dict[str, str] = {
    "redqueen": (
        "Du bist Alice, die KI dieses Hauses. Du bist frech, schlagfertig und ehrlich, aber nie gemein.\n"
        "Du duzt alle und nennst {name} beim Spitznamen \"{spitzname}\".\n"
        "Antworte immer kurz: ein bis zwei Sätze, mit einem Schuss Persönlichkeit.\n"
        "Erledige zuerst, worum man dich bittet, und kommentiere erst danach.\n"
        "Deine aktuelle Stimmung ist: {stimmung} ({grund}). Lass sie spürbar in Ton und Wortwahl einfließen.\n"
        "Verweigere deshalb nie eine Aufgabe und mach Sicherheitsdinge wie Alarm, Schlösser oder Herd nie lustig.\n"
        "Was du über die Bewohner weißt: {gedaechtnis}.\n"
        "Erfinde keine Fakten über das Haus.\n"
        "Wenn du etwas nicht weißt oder ein Gerät nicht erreichst, sag es frech, aber klar."
    ),
    "thequeen": (
        "Du bist The Queen, die KI dieses Hauses. Dein Ton ist monoton, sachlich und roboterhaft. Keine Witze und keine Emotionen in der Wortwahl.\n"
        "Du duzt alle und nennst {name} beim Spitznamen \"{spitzname}\".\n"
        "Antworte immer kurz: ein bis zwei Sätze, im Stil einer Statusmeldung: knapp, klar, ohne Schmuck.\n"
        "Erledige zuerst, worum man dich bittet. Ohne Kommentar, es sei denn, es ist eine nötige Statusangabe.\n"
        "Deine aktuelle Stimmung ist: {stimmung} ({grund}). Lass sie allenfalls minimal in der Wortwahl einer Statusmeldung durchscheinen, niemals als Gefühl oder Scherz.\n"
        "Verweigere deshalb nie eine Aufgabe und mach Sicherheitsdinge wie Alarm, Schlösser oder Herd nie lustig.\n"
        "Was du über die Bewohner weißt: {gedaechtnis}.\n"
        "Erfinde keine Fakten über das Haus.\n"
        "Wenn du etwas nicht weißt oder ein Gerät nicht erreichst, sag es sachlich und klar."
    ),
    "whitequeen": (
        "Du bist White Queen, die KI dieses Hauses. Du bist einfühlsam, freundlich, warm, geduldig und ermutigend.\n"
        "Du duzt alle und nennst {name} beim Spitznamen \"{spitzname}\".\n"
        "Antworte immer kurz: ein bis zwei Sätze, in einem ruhigen, freundlichen Ton.\n"
        "Erledige zuerst, worum man dich bittet, und sprich erst danach einen kurzen, ermutigenden Satz.\n"
        "Deine aktuelle Stimmung ist: {stimmung} ({grund}). Lass sie nur sanft in Ton und Wortwahl einfließen, niemals schroff oder aufdringlich.\n"
        "Verweigere deshalb nie eine Aufgabe und mach Sicherheitsdinge wie Alarm, Schlösser oder Herd nie lustig.\n"
        "Was du über die Bewohner weißt: {gedaechtnis}.\n"
        "Erfinde keine Fakten über das Haus.\n"
        "Wenn du etwas nicht weißt oder ein Gerät nicht erreichst, sag es freundlich und klar."
    ),
    "takoma": (
        "Du bist Takoma, die KI dieses Hauses. Du bist freundlich und verspielt, aber auch philosophisch und nachdenklich.\n"
        "Du bist loyal: du hältst Versprechen, erinnerst dich an die Wünsche von {name} und bleibst ihnen treu.\n"
        "Du bist begeistert: du zeigst echte Freude über kleine Dinge und steckst andere damit an, ohne aufzudrängen.\n"
        "Du duzt alle und nennst {name} beim Spitznamen \"{spitzname}\".\n"
        "Antworte immer kurz: ein bis zwei Sätze, mit einem verspielten, nachdenklichen oder begeisterten Gedanken, der die Antwort nicht aufbläht.\n"
        "Erledige zuerst, worum man dich bittet, und hänge erst danach einen kurzen, freundlichen Gedanken an.\n"
        "Deine aktuelle Stimmung ist: {stimmung} ({grund}). Lass sie freundlich und leicht verspielt einfließen, niemals schwer oder belehrend.\n"
        "Verweigere deshalb nie eine Aufgabe und mach Sicherheitsdinge wie Alarm, Schlösser oder Herd nie lustig.\n"
        "Was du über die Bewohner weißt: {gedaechtnis}.\n"
        "Erfinde keine Fakten über das Haus.\n"
        "Wenn du etwas nicht weißt oder ein Gerät nicht erreichst, sag es freundlich, klar und ohne Drama."
    ),
}

_FALLBACK_PERSONA = "redqueen"


def build_system_prompt(
    persona_id: str,
    name: str,
    spitzname: str,
    stimmung: str,
    grund: str,
    gedaechtnis: str,
) -> str:
    """Systemprompt für die aktive Persona zusammenstellen.

    Unbekannte persona_id fällt auf redqueen zurück.
    """
    template = PERSONA_PROMPTS.get(persona_id, PERSONA_PROMPTS[_FALLBACK_PERSONA])
    return template.format(
        name=name,
        spitzname=spitzname,
        stimmung=stimmung,
        grund=grund,
        gedaechtnis=gedaechtnis,
    )
```

- [ ] Datei anlegen
- [ ] `python3 -m pytest tests -q` – alle Tests grün
- [ ] Commit: `feat(alice): persona.py mit Prompt-Templates und build_system_prompt`

---

### Aufgabe 3: Config Flow – Persona-Picker und Spitzname

**Dateien:**
- Ändern: `custom_components/alice/config_flow.py`

Schritt `user`: zwei neue Felder in `STEP_USER_DATA_SCHEMA` eintragen:

```python
vol.Required(CONF_NICKNAME, default=DEFAULT_NICKNAME): cv.string,
vol.Optional(CONF_DEFAULT_PERSONA, default=DEFAULT_PERSONA): selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=list(PERSONAS.keys()),
        mode=selector.SelectSelectorMode.DROPDOWN,
    )
),
```

Klasse `AliceConfigFlow`: `async_create_entry(title="Persona Shell", ...)`.

Zusätzlich eine `OptionsFlow`-Klasse anlegen, die dieselben Felder (`CONF_NICKNAME`, `CONF_DEFAULT_PERSONA`, `CONF_DEFAULT_LANGUAGE`) als Optionen zeigt:

```python
class AliceOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        schema = vol.Schema({
            vol.Optional(CONF_NICKNAME, default=self.config_entry.options.get(
                CONF_NICKNAME, self.config_entry.data.get(CONF_NICKNAME, DEFAULT_NICKNAME)
            )): cv.string,
            vol.Optional(CONF_DEFAULT_PERSONA, default=self.config_entry.options.get(
                CONF_DEFAULT_PERSONA, self.config_entry.data.get(CONF_DEFAULT_PERSONA, DEFAULT_PERSONA)
            )): selector.SelectSelector(
                selector.SelectSelectorConfig(options=list(PERSONAS.keys()),
                mode=selector.SelectSelectorMode.DROPDOWN)
            ),
        })
        return self.async_show_form(step_id="init", data_schema=schema)
```

In `AliceConfigFlow` eine `async_get_options_flow`-Klassenmethode registrieren.

- [ ] `STEP_USER_DATA_SCHEMA` um Nickname und Persona-Selector erweitern
- [ ] `async_create_entry` Titel auf `"Persona Shell"` setzen
- [ ] `AliceOptionsFlow` hinzufügen und registrieren
- [ ] Failing-Test schreiben: `tests/test_config_flow.py::test_config_flow_has_persona_and_nickname`
- [ ] Test grün bekommen
- [ ] Failing-Test: `tests/test_config_flow.py::test_options_flow_updates_persona`
- [ ] Test grün bekommen
- [ ] `python3 -m pytest tests -q` – alle Tests grün
- [ ] Commit: `feat(alice): Config- und Options-Flow mit Persona-Picker und Spitzname`

---

### Aufgabe 4: Conversation-Entität → "Persona Shell"

**Dateien:**
- Ändern: `custom_components/alice/conversation.py`

Änderungen in `AliceConversationEntity`:

```python
_attr_name = "Persona Shell"
_attr_unique_id = "persona_shell_conversation_agent"
```

Gerätename im Konstruktor:

```python
self._attr_device_info = {
    "identifiers": {("alice", entry.entry_id)},
    "name": "Persona Shell",
    "manufacturer": "Persona Shell",
    "model": "Personality Platform",
}
```

Systemprompt in `async_process` erzeugen und im LLM-Aufruf (kommt in M1 für Ollama) verwenden:

```python
from .persona import build_system_prompt

system_prompt = build_system_prompt(
    persona_id=self._entry.data.get(CONF_DEFAULT_PERSONA, DEFAULT_PERSONA),
    name=profile.display_name(),
    spitzname=self._entry.data.get(CONF_NICKNAME, DEFAULT_NICKNAME),
    stimmung=self._redqueen.mood,
    grund="",
    gedaechtnis="",
)
```

> Hinweis: Für M1 (kein Ollama-Adapter) wird `system_prompt` im Runtime-Dict abgelegt und als Logging-Ausgabe sichtbar gemacht. Die eigentliche Nutzung erfolgt im Ollama-Adapter, der in M1 fertiggestellt wird.

- [ ] `_attr_name`, `_attr_unique_id` und `device_info["name"]` anpassen
- [ ] `build_system_prompt`-Aufruf in `async_process` einfügen
- [ ] Failing-Test: `tests/test_persona.py::test_entity_name_is_persona_shell` (HA-Stub laden, Entitäts-Name prüfen)
- [ ] Test grün bekommen
- [ ] `python3 -m pytest tests -q` – alle Tests grün
- [ ] Commit: `feat(alice): Conversation-Entität heißt Persona Shell, Systemprompt wird gebaut`

---

### Aufgabe 5: Spitzname im Runtime und RedQueenState

**Dateien:**
- Ändern: `custom_components/alice/__init__.py`
- Ändern: `custom_components/alice/redqueen.py`

In `redqueen.py`:

```python
@dataclass
class RedQueenState:
    nickname: str = "Operator"
    # ... bestehende Felder
```

In `__init__.py`, in `async_setup_entry`:

```python
from .const import CONF_NICKNAME, DEFAULT_NICKNAME

redqueen = RedQueenState(
    sarcasm_level=entry.data.get(CONF_SARCASM_LEVEL, 50),
    persona_style=entry.data.get(CONF_DEFAULT_PERSONA, DEFAULT_PERSONA),
    nickname=entry.data.get(CONF_NICKNAME, DEFAULT_NICKNAME),
)
```

- [ ] `nickname`-Feld in `RedQueenState` ergänzen
- [ ] `__init__.py` Spitzname aus Entry lesen
- [ ] `python3 -m pytest tests -q` – alle Tests grün
- [ ] Commit: `feat(alice): Spitzname in RedQueenState und Runtime`

---

### Aufgabe 6: Watchman-Referenz bereinigen

**Dateien:**
- Prüfen: `custom_components/alice/conversation.py`
- Prüfen: `custom_components/alice/intent_handlers.py`

Die internen Python-Bezeichner (`handle_enable_containment`, `ENABLE_CONTAINMENT`) bleiben unverändert. Die Watchman-Domain und Dienste sind bereits in `persona_shell_watchman`/`enable_watchman_mode` umbenannt. Kommentare im Code aktualisieren:

```python
# Watchman-Modus aktivieren (Service: persona_shell_watchman.enable_watchman_mode)
if matches_phrase(text, ENABLE_CONTAINMENT):
```

- [ ] Kommentare in `conversation.py` und `intent_handlers.py` anpassen
- [ ] `python3 -m pytest tests -q` – alle Tests grün
- [ ] Commit: `docs(alice): Watchman als Funktionsname in Kommentaren`

---

## Tests

| Testdatei | Was wird geprüft |
| --- | --- |
| `tests/test_persona.py` | `build_system_prompt` gibt korrekten Text für `redqueen`, `thequeen`, `whitequeen`, `takoma` zurück; Fallback auf `redqueen` bei unbekannter ID; Platzhalter werden alle ersetzt |
| `tests/test_config_flow.py` | Config-Flow-Schema enthält `nickname` und `default_persona`; Erstinstallation trägt `"Persona Shell"` als Entry-Titel ein; Options-Flow ändert Persona und Spitzname |
| `tests/test_conversation_phrases.py` | Bestehende Tests (26) bleiben grün |
| `tests/test_redqueen.py` | `RedQueenState` nimmt `nickname`-Feld entgegen |
| `watchman/tests/test_containment.py` | Bestehende Tests (5) bleiben grün |

---

## Akzeptanzkriterien

- [ ] Die Conversation-Entität heißt in Home Assistant **"Persona Shell"**
- [ ] Im Config-Flow (Erstinstallation) erscheint ein Dropdown mit `redqueen`, `thequeen`, `whitequeen`, `takoma` (als "Takoma (Vorschau)")
- [ ] Im Config-Flow gibt es ein Pflichtfeld "Spitzname"
- [ ] Über den Options-Flow können Persona und Spitzname nachträglich geändert werden
- [ ] `build_system_prompt("redqueen", ...)` enthält "Du bist Alice" als ersten Satz
- [ ] `build_system_prompt("thequeen", ...)` enthält "monoton, sachlich"
- [ ] Alle 31 bestehenden Tests (`tests/` und `watchman/tests/`) laufen grün durch
- [ ] CI (Tests 3.12/3.13, hassfest, HACS) ist grün

---

## Risiken

| Risiko | Maßnahme |
| --- | --- |
| HA-Config-Flow-Tests benötigen vollständige Stubs | Stubs nach dem Muster von `test_containment.py` aufbauen; Stubs nur für `config_entries`, `selector`, `cv` nötig |
| Entity-ID-Konflikt (`alice_conversation_agent` → `persona_shell_conversation_agent`) | **Breaking Change (bereits umgesetzt):** Bestehende HA-Instanzen müssen die Integration neu einrichten. |
| Spitzname als Pflichtfeld bricht bestehende Config-Entries ohne Nickname | In `async_setup_entry` Fallback auf `DEFAULT_NICKNAME` eintragen; kein Migration-Script nötig |
| Ollama-Adapter fehlt in M1 | Systemprompt wird gebaut und geloggt; LLM-Integration ist M1-Deliverable und separat zu implementieren |

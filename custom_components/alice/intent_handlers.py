"""Alice-Intent-Handler für Watchman-Erweiterungsbefehle."""

from __future__ import annotations

from homeassistant.core import HomeAssistant

_WATCHMAN_DOMAIN = "persona_shell_watchman"


async def handle_enable_containment(hass: HomeAssistant) -> str:
    """Watchman-Modus über den Erweiterungsdienst aktivieren."""
    await hass.services.async_call(
        _WATCHMAN_DOMAIN,
        "enable_watchman_mode",
        blocking=True,
    )
    return "Watchman-Modus aktiviert."


async def handle_disable_containment(hass: HomeAssistant) -> str:
    """Watchman-Modus über den Erweiterungsdienst deaktivieren."""
    await hass.services.async_call(
        _WATCHMAN_DOMAIN,
        "disable_watchman_mode",
        blocking=True,
    )
    return "Watchman-Modus deaktiviert."


async def handle_acknowledge_alarm(hass: HomeAssistant, pin: str) -> str:
    """Aktiven Alarm mit PIN bestätigen."""
    await hass.services.async_call(
        _WATCHMAN_DOMAIN,
        "acknowledge_alarm",
        {"pin": pin},
        blocking=True,
    )
    return "Alarm-Bestätigung gesendet."

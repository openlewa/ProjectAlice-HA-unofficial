"""Button-Plattform für Watchman."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Watchman-Buttons einrichten."""
    controller = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            EnableWatchmanButton(controller, entry),
            DisableWatchmanButton(controller, entry),
            TestAlarmOutputButton(controller, entry),
        ]
    )


class WatchmanButton(ButtonEntity):
    """Gemeinsames Button-Verhalten für Watchman."""

    _attr_has_entity_name = True

    def __init__(self, controller, entry: ConfigEntry) -> None:
        self._controller = controller
        self._entry = entry
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": entry.title,
            "manufacturer": "Persona Shell",
            "model": "Watchman",
        }


class EnableWatchmanButton(WatchmanButton):
    """Watchman-Modus aktivieren."""

    _attr_name = "Enable Watchman Mode"
    _attr_unique_id = f"{DOMAIN}_enable_watchman"
    _attr_icon = "mdi:shield-check"

    async def async_press(self) -> None:
        await self._controller.enable()


class DisableWatchmanButton(WatchmanButton):
    """Watchman-Modus deaktivieren."""

    _attr_name = "Disable Watchman Mode"
    _attr_unique_id = f"{DOMAIN}_disable_watchman"
    _attr_icon = "mdi:shield-off"

    async def async_press(self) -> None:
        await self._controller.disable()


class TestAlarmOutputButton(WatchmanButton):
    """Kurzen Alarmausgangstest auslösen."""

    _attr_name = "Test Alarm Output"
    _attr_unique_id = f"{DOMAIN}_test_alarm_output"
    _attr_icon = "mdi:alarm-light"

    async def async_press(self) -> None:
        self._controller.runtime.acoustic_alarm_active = True
        await self._controller._notify()
        self._controller.runtime.acoustic_alarm_active = False
        await self._controller._notify()

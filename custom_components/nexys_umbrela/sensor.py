"""Počty osob."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import UmbrelaEntity
from .radar import COUNT, SURE, Radar


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Přidá počty osob."""
    add([PeopleSensor(entry.runtime_data, "people", COUNT), PeopleSensor(entry.runtime_data, "people_seen", SURE)])


class PeopleSensor(UmbrelaEntity, SensorEntity):
    """Počet osob v místnosti."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, radar: Radar, key: str, source: str) -> None:
        super().__init__(radar, key)
        self._attr_translation_key = key
        self._source = source

    @property
    def native_value(self) -> int | None:
        """Hodnota z radaru."""
        return self.radar.count(self._source)

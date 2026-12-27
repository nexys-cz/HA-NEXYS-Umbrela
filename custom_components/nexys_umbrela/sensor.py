"""Počty osob."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, REPOSITORY, VERSION
from .entity import ReleaseEntity, UmbrelaEntity
from .radar import COUNT, SURE, Radar
from .rooms import MAIN, subentry


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Přidá počty osob."""
    radar, release = entry.runtime_data, hass.data[DOMAIN]["release"]
    add([PeopleSensor(radar, "people", COUNT), PeopleSensor(radar, "people_seen", SURE)], config_subentry_id=subentry(entry, MAIN).subentry_id)
    add([
        VersionSensor(radar, release, "integration_version"),
        SourceSensor(radar, release, "integration_source"),
    ])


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


class VersionSensor(ReleaseEntity, SensorEntity):
    """Verze integrace, která právě běží."""

    _attr_icon = "mdi:tag-outline"
    _attr_native_value = VERSION


class SourceSensor(ReleaseEntity, SensorEntity):
    """Odkud integrace je."""

    _attr_icon = "mdi:github"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["marketplace", "hacs", "manual"]
    _attr_extra_state_attributes = {"repository": f"https://github.com/{REPOSITORY}"}

    @property
    def native_value(self) -> str:
        """Marketplace, HACS, nebo ruční instalace."""
        return self.release.source

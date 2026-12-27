"""Společný základ entit."""

from __future__ import annotations

from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, VERSION
from .radar import Radar
from .release import Release


class UmbrelaEntity(Entity):
    """Entita jednoho radaru."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, radar: Radar, key: str) -> None:
        self.radar = radar
        self._attr_unique_id = f"{radar.mac}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, radar.mac)},
            name=radar.entry.title,
            manufacturer="NEXYS",
            model="Umbrela",
            sw_version=f"{radar.version or '?'} (integrace {VERSION})",
            configuration_url=f"http://{radar.host}/radar",
        )

    @property
    def available(self) -> bool:
        """Dostupná, dokud radar odpovídá."""
        return self.radar.online

    async def async_added_to_hass(self) -> None:
        """Poslouchat změny."""
        self.async_on_remove(self.radar.listen(self.async_write_ha_state))


class ReleaseEntity(UmbrelaEntity):
    """Údaj o integraci. Na spojení s radarem nezávisí."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, radar: Radar, release: Release, key: str) -> None:
        super().__init__(radar, key)
        self.release = release
        self._attr_translation_key = key

    @property
    def available(self) -> bool:
        """Vždy."""
        return True

    async def async_added_to_hass(self) -> None:
        """Poslouchat jen verzi, ne radar."""
        self.async_on_remove(self.release.listen(self.async_write_ha_state))

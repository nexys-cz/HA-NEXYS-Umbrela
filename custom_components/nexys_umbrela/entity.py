"""Společný základ entit."""

from __future__ import annotations

from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .radar import Radar
from .release import Release
from .rooms import hub_id


class UmbrelaEntity(Entity):
    """Entita místnosti s radarem."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, radar: Radar, key: str) -> None:
        self.radar = radar
        self._attr_unique_id = f"{radar.mac}_{key}"
        # Zařízení zakládá rooms.py, entita se k němu jen přihlásí
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, radar.mac)})

    @property
    def available(self) -> bool:
        """Dostupná, dokud radar odpovídá."""
        return self.radar.online

    async def async_added_to_hass(self) -> None:
        """Poslouchat změny."""
        self.async_on_remove(self.radar.listen(self.async_write_ha_state))


class ReleaseEntity(UmbrelaEntity):
    """Údaj o integraci, patří Umbrele jako celku. Na spojení s radarem nezávisí."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, radar: Radar, release: Release, key: str) -> None:
        super().__init__(radar, key)
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, hub_id(radar.mac))})
        self.release = release
        self._attr_translation_key = key

    @property
    def available(self) -> bool:
        """Vždy."""
        return True

    async def async_added_to_hass(self) -> None:
        """Poslouchat jen verzi, ne radar."""
        self.async_on_remove(self.release.listen(self.async_write_ha_state))

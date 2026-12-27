"""Společný základ entit."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, VERSION
from .radar import Radar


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

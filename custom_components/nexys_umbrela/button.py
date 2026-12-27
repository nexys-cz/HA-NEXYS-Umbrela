"""Ruční kontrola nové verze integrace."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .entity import ReleaseEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Přidá tlačítko."""
    add([CheckButton(entry.runtime_data, hass.data[DOMAIN]["release"], "integration_check")])


class CheckButton(ReleaseEntity, ButtonEntity):
    """Zeptat se GitHubu hned."""

    _attr_icon = "mdi:refresh"

    async def async_press(self) -> None:
        """Zkontroluje verzi a obnoví ji i v Marketplace nebo HACS."""
        if not await self.release.async_check(again=True):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="no_answer")

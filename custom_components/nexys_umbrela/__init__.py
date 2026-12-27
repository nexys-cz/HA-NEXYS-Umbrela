"""NEXYS Umbrela: stropní radary v Home Assistantu."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
import time

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import SOURCE_INTEGRATION_DISCOVERY, ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_NAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv, device_registry as dr, discovery_flow
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.typing import ConfigType

from .const import CONF_AREA, CONF_MAC, DOMAIN, RELEASE_HOURS, SCAN_HOURS, VERSION
from .discovery import async_relocate, async_scan
from .radar import Radar, places_store
from .release import Release
from .websocket import async_register

PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
CARD_URL = "/nexys_umbrela/nexys-umbrela-card.js"

type UmbrelaConfigEntry = ConfigEntry[Radar]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Karta s mapou a hledání dalších radarů."""
    release = Release(hass)
    hass.data[DOMAIN] = {"release": release}
    async_register(hass)
    card = Path(__file__).parent / "www" / "nexys-umbrela-card.js"
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(card), False)])
    frontend.add_extra_js_url(hass, f"{CARD_URL}?v={VERSION}")

    async def look(_now=None) -> None:
        entries = {e.unique_id: e for e in hass.config_entries.async_entries(DOMAIN)}
        for item in await async_scan(hass):
            entry = entries.get(item.mac)
            if entry is None or (CONF_HOST in entry.data and entry.data[CONF_HOST] != item.host):
                discovery_flow.async_create_flow(
                    hass, DOMAIN, context={"source": SOURCE_INTEGRATION_DISCOVERY},
                    data={CONF_HOST: item.host, CONF_MAC: item.mac, CONF_NAME: item.label},
                )

    hass.async_create_background_task(look(), "nexys_umbrela hledani")
    async_track_time_interval(hass, look, timedelta(hours=SCAN_HOURS), cancel_on_shutdown=True)
    hass.async_create_background_task(release.async_check(), "nexys_umbrela verze")
    async_track_time_interval(hass, release.async_check, timedelta(hours=RELEASE_HOURS), cancel_on_shutdown=True)
    # HACS se může načíst až po této integraci
    async_at_started(hass, release.refresh)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: UmbrelaConfigEntry) -> bool:
    """Připojí jeden radar."""
    radar = Radar(hass, entry)
    if not await radar.async_start():
        # Mohl dostat jinou IP adresu; hledat nejvýš jednou za 10 minut
        searched = hass.data[DOMAIN].setdefault("searched", {})
        if time.monotonic() - searched.get(radar.mac, -1e9) > 600:
            searched[radar.mac] = time.monotonic()
            await async_relocate(hass, radar.mac)
        raise ConfigEntryNotReady(f"Radar na adrese {entry.data[CONF_HOST]} neodpovídá")
    entry.runtime_data = radar

    # Místnost zvolená při přidání, jen poprvé; potom platí to, co je v Home Assistantu
    devices = dr.async_get(hass)
    if not dr.async_entries_for_config_entry(devices, entry.entry_id):
        device = devices.async_get_or_create(config_entry_id=entry.entry_id, identifiers={(DOMAIN, radar.mac)}, name=entry.title)
        if area := entry.data.get(CONF_AREA):
            devices.async_update_device(device.id, area_id=area)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options))
    return True


async def _async_options(hass: HomeAssistant, entry: UmbrelaConfigEntry) -> None:
    """Nové propojení nebo název: karta se překreslí, radar zůstane připojený."""
    if entry.state is ConfigEntryState.LOADED:
        entry.runtime_data.refresh()


async def async_unload_entry(hass: HomeAssistant, entry: UmbrelaConfigEntry) -> bool:
    """Odpojí radar."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: UmbrelaConfigEntry) -> None:
    """Smaže, co si integrace o radaru pamatovala."""
    await places_store(hass, entry.entry_id).async_remove()

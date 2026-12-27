"""Data pro kartu s mapou. Jdou přes Home Assistant, takže fungují i zvenku."""

from __future__ import annotations

from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN
from .radar import Radar


@callback
def async_register(hass: HomeAssistant) -> None:
    """Zaregistruje příkazy."""
    websocket_api.async_register_command(hass, ws_list)
    websocket_api.async_register_command(hass, ws_watch)
    websocket_api.async_register_command(hass, ws_history)
    websocket_api.async_register_command(hass, ws_page)


@websocket_api.websocket_command({vol.Required("type"): "nexys_umbrela/list"})
@callback
def ws_list(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Seznam radarů."""
    entries = hass.config_entries.async_entries(DOMAIN, include_ignore=False, include_disabled=False)
    connection.send_result(msg["id"], [{"id": e.unique_id, "title": e.title} for e in entries])


@websocket_api.websocket_command({vol.Required("type"): "nexys_umbrela/history", vol.Required("radar"): str})
@websocket_api.async_response
async def ws_history(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Příchody a odchody z paměti radaru."""
    entry = hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, msg["radar"])
    if entry is None or entry.state is not ConfigEntryState.LOADED:
        connection.send_error(msg["id"], "not_ready", "Radar není dostupný")
        return
    try:
        connection.send_result(msg["id"], await entry.runtime_data.async_history())
    except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, IndexError, TypeError):
        connection.send_error(msg["id"], "not_ready", "Historii se nepodařilo načíst")


@websocket_api.websocket_command({vol.Required("type"): "nexys_umbrela/page", vol.Required("radar"): str})
@websocket_api.async_response
async def ws_page(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Stránka radaru; karta ji ukáže odděleně od Home Assistantu a data jí předá sama."""
    entry = hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, msg["radar"])
    if entry is None or entry.state is not ConfigEntryState.LOADED:
        connection.send_error(msg["id"], "not_ready", "Radar není dostupný")
        return
    try:
        connection.send_result(msg["id"], await entry.runtime_data.async_page())
    except (aiohttp.ClientError, TimeoutError):
        connection.send_error(msg["id"], "not_ready", "Stránku radaru se nepodařilo načíst")


@websocket_api.websocket_command({vol.Required("type"): "nexys_umbrela/watch", vol.Required("radar"): str})
@callback
def ws_watch(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Posílá místnost a osoby, dokud je karta otevřená."""
    entry = hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, msg["radar"])
    if entry is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "Radar není přidaný")
        return
    if entry.state is not ConfigEntryState.LOADED:
        connection.send_error(msg["id"], "not_ready", "Radar není dostupný")
        return
    radar: Radar = entry.runtime_data
    sent: dict[str, Any] = {}

    @callback
    def push() -> None:
        now = {"scene": radar.scene(), "people": radar.dots()}
        change = {k: v for k, v in now.items() if k not in sent or sent[k] != v}
        if change:
            sent.update(change)
            connection.send_message(websocket_api.event_message(msg["id"], change))

    stop = radar.watch(push)

    @callback
    def ended() -> None:
        connection.send_message(websocket_api.event_message(msg["id"], {"gone": True}))

    remove = entry.async_on_state_change(lambda: entry.state is not ConfigEntryState.LOADED and ended())

    @callback
    def unsubscribe() -> None:
        stop()
        remove()

    connection.subscriptions[msg["id"]] = unsubscribe
    connection.send_result(msg["id"])
    push()

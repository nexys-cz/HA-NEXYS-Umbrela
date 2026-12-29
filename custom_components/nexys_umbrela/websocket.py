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
from .rooms import MAIN, card_id, ordered, split_id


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
    """Seznam místností. Umbrela, která se ještě nepřipojila, má jen tu svou."""
    entries, out = hass.config_entries.async_entries(DOMAIN, include_ignore=False, include_disabled=False), []
    for entry in entries:
        ready = entry.state is ConfigEntryState.LOADED
        for sub in ordered(entry) or [None]:
            key, name = (sub.unique_id, sub.title) if sub else (MAIN, entry.title)
            out.append({
                "id": entry.runtime_data.rooms_known.card(key) if ready else card_id(entry.unique_id, key),
                "title": f"{entry.title} – {name}" if len(entries) > 1 and name != entry.title else name,
                "guest": key != MAIN, "ready": ready,
            })
    connection.send_result(msg["id"], out)


@websocket_api.websocket_command({vol.Required("type"): "nexys_umbrela/history", vol.Required("radar"): str})
@websocket_api.async_response
async def ws_history(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Příchody a odchody z paměti radaru."""
    entry = hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, split_id(msg["radar"])[0])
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
    entry = hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, split_id(msg["radar"])[0])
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
    entry = hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, split_id(msg["radar"])[0])
    if entry is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "Radar není přidaný")
        return
    if entry.state is not ConfigEntryState.LOADED:
        connection.send_error(msg["id"], "not_ready", "Radar není dostupný")
        return
    radar: Radar = entry.runtime_data
    wanted = split_id(msg["radar"])[1]
    room = radar.rooms_known.room(wanted)
    sent: dict[str, Any] = {}

    @callback
    def push() -> None:
        if radar.rooms_known.room(wanted) != room:  # radar se přepnul, karta se připojí znovu
            if "moved" not in sent:
                sent["moved"] = True
                connection.send_message(websocket_api.event_message(msg["id"], {"moved": True}))
            return
        scene = radar.scene(room)
        if scene is None:
            if sent.get("scene") is not None or not sent:
                sent["scene"] = None
                ended()
            return
        now = {"scene": scene, "people": radar.dots(room)}
        change = {k: v for k, v in now.items() if k not in sent or sent[k] != v}
        if change:
            sent.update(change)
            connection.send_message(websocket_api.event_message(msg["id"], change))

    @callback
    def ended() -> None:
        connection.send_message(websocket_api.event_message(msg["id"], {"gone": True}))

    stop = radar.watch(push, room)
    remove = entry.async_on_state_change(lambda: entry.state is not ConfigEntryState.LOADED and ended())

    @callback
    def unsubscribe() -> None:
        stop()
        remove()

    connection.subscriptions[msg["id"]] = unsubscribe
    connection.send_result(msg["id"])
    push()

"""Místnosti jedné Umbrely.

Zakládají se a kreslí na stránce radaru. V Home Assistantu je každá samostatná
položka pod Umbrelou a má vlastní nastavení: entity, co ukázat a hodnoty nad mapou.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState, ConfigSubentry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.helpers.storage import Store

from .const import CONF_AREA, CONF_LINKS, CONF_MAC, CONF_ROOM, CONF_SHOW, DOMAIN

if TYPE_CHECKING:
    from .radar import Radar

ROOM = "room"    # druh položky v Home Assistantu
MAIN = "radar"   # místnost, kde visí radar; ostatní se poznají podle stálého čísla z radaru
MOVED = "moved"  # nastavení z verzí před 0.9.0 už je u místnosti
HUB_KEYS = ("integration_update", "integration_check", "integration_version", "integration_source")
_HEAD = re.compile(r"m1\nM,(\d+),(\d+),(\d+),(\d),(\d+),([^\n]+)\n(.*)", re.S)


@dataclass
class Room:
    """Místnost, jak ji zná radar."""

    key: str
    id: int = 0       # pořadí v paměti radaru, může se změnit
    name: str = ""
    rev: int = 0
    text: str = ""    # celý záznam z radaru, u místnosti s radarem prázdný
    uid: str = ""     # stálé číslo, jen u místnosti s radarem; jinde je to key

    @property
    def plan(self) -> str:
        """Výkres bez hlavičky."""
        found = _HEAD.fullmatch(self.text)
        return found[7] if found else ""

    def holds(self, text: str) -> bool:
        """Patří záznam opravdu téhle místnosti?"""
        found = _HEAD.fullmatch(text)
        return found is not None and found[5] == self.key and found[7].startswith("v1\n") and text.endswith("\n")


def listed(data: dict[str, Any]) -> dict[str, Room]:
    """Místnost s radarem a ty, které mají zaškrtnuto Zobrazit v Home Assistantu."""
    out: dict[str, Room] = {}
    for item in data["rooms"]:
        number, name = int(item["id"]), str(item["name"]).strip()
        key = str(int(item["uid"])) if number else MAIN
        if not number or item["ha"]:
            out[key] = Room(key, number, name, int(item["rev"]), uid="" if number else str(int(item["uid"])))
    if MAIN not in out:
        raise ValueError("chybí místnost s radarem")
    return out


def subentry(entry: ConfigEntry, key: str) -> ConfigSubentry | None:
    """Položka místnosti v Home Assistantu."""
    return next((s for s in entry.subentries.values() if s.subentry_type == ROOM and s.unique_id == key), None)


def ordered(entry: ConfigEntry) -> list[ConfigSubentry]:
    """Místnosti ve stejném pořadí jako na stránce radaru."""
    known = list(entry.runtime_data.rooms) if entry.state is ConfigEntryState.LOADED else [MAIN]
    return sorted(
        (s for s in entry.subentries.values() if s.subentry_type == ROOM),
        key=lambda s: (known.index(s.unique_id) if s.unique_id in known else len(known), s.title.casefold()),
    )


def card_id(mac: str, key: str) -> str:
    """Označení zařízení místnosti; ta, kde je radar, má stejné jako dřív celý radar."""
    return mac if key == MAIN else f"{mac}/{key}"


def split_id(value: str) -> tuple[str, str]:
    """Umbrela a stálé číslo místnosti, jak je má uložené karta."""
    mac, _, uid = value.partition("/")
    return mac, uid


def rooms_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Které místnosti už v Home Assistantu byly a nastavení těch odebraných."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}.rooms")


class Rooms:
    """Drží položky v Home Assistantu podle místností v radaru."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, radar: Radar) -> None:
        self.hass = hass
        self.entry = entry
        self.radar = radar
        self._store = rooms_store(hass, entry.entry_id)
        self._known: set[str] = set()
        self._kept: dict[str, dict[str, Any]] = {}
        self.home = ""   # číslo první místnosti; karta ji má uloženou jen jako adresu Umbrely
        self.main = ""   # číslo místnosti, kde radar visel naposledy
        self._areas: dict[str, str] = {}  # oblast místnosti, ze které radar právě odešel

    async def async_load(self) -> None:
        """Načte, co už bylo."""
        data = await self._store.async_load() or {}
        self._known, self._kept = set(data.get("known", ())), dict(data.get("kept", {}))
        self.main = str(data.get("main", ""))
        self.home = str(data.get("home") or self.radar.first_room)

    def _save(self) -> None:
        self._store.async_delay_save(lambda: {"known": sorted(self._known), "kept": self._kept, "main": self.main, "home": self.home}, 1)

    # ---- karta: místnost se pozná podle stálého čísla, ne podle názvu ani radaru ----
    def card(self, key: str) -> str:
        """Označení místnosti pro kartu. Zůstává stejné, i když se radar přepne jinam."""
        mac, uid = self.entry.data[CONF_MAC], self.radar.rooms[MAIN].uid if key == MAIN else key
        if uid in ("", "0") or uid == self.home:
            return mac
        return f"{mac}/{uid}"

    def room(self, uid: str) -> str:
        """Místnost, kterou má karta ukázat; prázdné číslo je první místnost."""
        now = self.radar.rooms[MAIN].uid
        uid = uid or self.home
        return MAIN if uid in ("", "0", now) else uid

    def removed(self) -> list[Room]:
        """Místnosti, které v Home Assistantu někdo smazal; samy se nevrátí."""
        return [r for k, r in self.radar.rooms.items() if k != MAIN and subentry(self.entry, k) is None]

    @callback
    def sync(self) -> list[str]:
        """Přidá, přejmenuje a odebere položky. Vrátí názvy přidaných."""
        entries, entry, added = self.hass.config_entries, self.entry, []
        before = (set(self._known), dict(self._kept), self.main, self.home)
        self._follow_radar()
        if not self.home and self.main:
            self.home = self.main
        main_lost = subentry(entry, MAIN) is None and entry.state is ConfigEntryState.LOADED
        for key, room in self.radar.rooms.items():
            title = room.name or entry.title
            if (sub := subentry(entry, key)) is not None:
                if self.radar.rooms_read:
                    entries.async_update_subentry(entry, sub, title=title)
            elif key == MAIN or key not in self._known:
                data = self._kept.pop(key, {})
                if key == MAIN and not entry.options.get(MOVED):
                    # Nastavení z dřívějška patří místnosti s radarem. Kopie zůstává pro případ návratu ke starší verzi.
                    data = {k: entry.options[k] for k in (CONF_LINKS, CONF_SHOW, CONF_ROOM) if entry.options.get(k)}
                    entries.async_update_entry(entry, options={**entry.options, MOVED: True})
                entries.async_add_subentry(entry, ConfigSubentry(data=MappingProxyType(data), subentry_type=ROOM, title=title, unique_id=key))
                if key != MAIN:
                    added.append(title)
            self._known.add(key)
        if self.radar.rooms_read:
            for sub in list(entry.subentries.values()):
                if sub.subentry_type == ROOM and sub.unique_id not in self.radar.rooms:
                    if sub.data:
                        self._kept[sub.unique_id] = dict(sub.data)
                    entries.async_remove_subentry(entry, sub.subentry_id)
            self._known &= set(self.radar.rooms)
        if (self._known, self._kept, self.main, self.home) != before:
            self._save()
        self._devices()
        if main_lost:
            entries.async_schedule_reload(entry.entry_id)
        return added

    @callback
    def _follow_radar(self) -> None:
        """Radar se přepnul do jiné místnosti: nastavení zůstane místnosti, ne radaru.

        Položka radaru se jen přejmenuje, čidla osob zůstanou tatáž. Vymění se,
        co má místnost vlastní: propojené entity, hodnoty nad mapou a oblast.
        """
        uid = self.radar.rooms[MAIN].uid
        if not self.radar.rooms_read or uid in ("", "0"):
            return
        old, self.main = self.main, uid
        home = subentry(self.entry, MAIN)
        if old in ("", uid) or home is None:
            return
        entries, came = self.hass.config_entries, subentry(self.entry, uid)
        data = dict(came.data) if came else self._kept.pop(uid, {})
        self._kept[old] = dict(home.data)
        self._swap_areas(old, came)
        if came:
            entries.async_update_subentry(self.entry, came, data={})
        entries.async_update_subentry(self.entry, home, data=data)

    @callback
    def _swap_areas(self, old: str, came: ConfigSubentry | None) -> None:
        registry, mac = dr.async_get(self.hass), self.entry.data[CONF_MAC]
        device = registry.async_get_device_by_identifier((DOMAIN, card_id(mac, MAIN)), self.entry.entry_id)
        if device is None:
            return
        if device.area_id:
            self._areas[old] = device.area_id
        other = registry.async_get_device_by_identifier((DOMAIN, card_id(mac, came.unique_id)), self.entry.entry_id) if came else None
        area = other.area_id if other else None
        if area is None and (same := ar.async_get(self.hass).async_get_area_by_name(self.radar.rooms[MAIN].name)):
            area = same.id
        registry.async_update_device(device.id, area_id=area)

    # ---- zařízení -------------------------------------------------------
    @callback
    def _devices(self) -> None:
        """Umbrela a pod ní její místnosti."""
        registry, entry, mac = dr.async_get(self.hass), self.entry, self.entry.data[CONF_MAC]
        page = f"http://{self.radar.host}/radar"
        hub = registry.async_get_or_create(
            config_entry_id=entry.entry_id, config_subentry_id=None, identifiers={(DOMAIN, hub_id(mac))}, name=entry.title,
            manufacturer="NEXYS", model="Umbrela", sw_version=self.radar.firmware, configuration_url=page,
        )
        for sub in entry.subentries.values():
            if sub.subentry_type != ROOM:
                continue
            mark = (DOMAIN, card_id(mac, sub.unique_id))
            old = registry.async_get_device_by_identifier(mark, entry.entry_id)
            if old is not None and old.config_subentry_id is None:
                self._adopt(old, sub, hub)
            device = registry.async_get_or_create(
                config_entry_id=entry.entry_id, config_subentry_id=sub.subentry_id, identifiers={mark}, name=sub.title,
                manufacturer="NEXYS", model="Místnost", sw_version=None, configuration_url=page, via_device_id=hub.id,
            )
            if old is None and device.area_id is None:
                area = entry.data.get(CONF_AREA) if sub.unique_id == MAIN else self._areas.pop(sub.unique_id, None)
                if area is None and (same := ar.async_get(self.hass).async_get_area_by_name(sub.title)):
                    area = same.id
                if area:
                    registry.async_update_device(device.id, area_id=area)

    @callback
    def _adopt(self, device: dr.DeviceEntry, sub: ConfigSubentry, hub: dr.DeviceEntry) -> None:
        """Zařízení z verzí před 0.9.0 se stane místností.

        Entity se musí přesunout první. Co by zůstalo na starém místě, to by
        Home Assistant při přesunu zařízení smazal i s nastavením.
        """
        entities, devices = er.async_get(self.hass), dr.async_get(self.hass)
        mac = self.entry.data[CONF_MAC]
        if device.area_id and not hub.area_id:
            devices.async_update_device(hub.id, area_id=device.area_id)
        for item in er.async_entries_for_config_entry(entities, self.entry.entry_id):
            if item.unique_id.removeprefix(f"{mac}_") in HUB_KEYS:
                entities.async_update_entity(item.entity_id, device_id=hub.id)
            elif item.config_subentry_id is None:
                entities.async_update_entity(item.entity_id, config_subentry_id=sub.subentry_id)
        devices.async_update_device(device.id, new_config_subentry_id=sub.subentry_id)


def hub_id(mac: str) -> str:
    """Označení zařízení Umbrela, pod kterým jsou místnosti."""
    return f"{mac}_umbrela"

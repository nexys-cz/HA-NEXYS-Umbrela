"""Hledání radarů v síti a zjištění, který je který.

Radar se ptáme přes rozhraní ESPHome (port 6053), kdo je. Odpoví typem zařízení
a adresou MAC, takže na názvu ani na IP adrese nezáleží.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass
import ipaddress
import logging

from homeassistant.components import network
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import format_mac

from .const import CONF_MAC, DOMAIN, NAME_PREFIX, PROJECT

_LOGGER = logging.getLogger(__name__)

API_PORT = 6053
_HELLO, _ASK_INFO, _DEVICE_INFO_REPLY = 1, 9, 10
_MAX_FRAME = 8192


@dataclass(frozen=True)
class Found:
    """Nalezený radar."""

    host: str
    mac: str
    name: str
    version: str = ""

    @property
    def label(self) -> str:
        """Název s koncovkou MAC, aby se radary se stejným názvem nepletly."""
        tail = self.mac.replace(":", "")[-6:]
        name = self.name or "NEXYS Umbrela"
        return name if tail in name.lower() else f"{name} {tail.upper()}"


def is_umbrela(project: str | None, name: str | None) -> bool:
    """Je to Umbrela? Rozhoduje typ zařízení, bez něj začátek názvu."""
    if project:
        return project.lower().startswith(PROJECT)
    return (name or "").lower().startswith(NAME_PREFIX)


def _varint(value: int) -> bytes:
    out = bytearray()
    while value > 127:
        out.append(value & 127 | 128)
        value >>= 7
    out.append(value)
    return bytes(out)


def _frame(kind: int, payload: bytes = b"") -> bytes:
    return b"\0" + _varint(len(payload)) + _varint(kind) + payload


async def _read_varint(reader: asyncio.StreamReader) -> int:
    value = shift = 0
    while shift < 35:
        byte = (await reader.readexactly(1))[0]
        value |= (byte & 127) << shift
        if byte < 128:
            return value
        shift += 7
    raise ValueError("vadné číslo")


def _texts(data: bytes) -> dict[int, str]:
    """Textová pole zprávy podle čísla pole."""
    out: dict[int, str] = {}
    pos = 0

    def number() -> int:
        nonlocal pos
        value = shift = 0
        while True:
            byte = data[pos]
            pos += 1
            value |= (byte & 127) << shift
            shift += 7
            if byte < 128:
                return value

    while pos < len(data):
        key = number()
        wire = key & 7
        if wire == 0:
            number()
        elif wire == 2:
            size = number()
            out[key >> 3] = data[pos : pos + size].decode("utf-8", "replace")
            pos += size
        elif wire == 5:
            pos += 4
        elif wire == 1:
            pos += 8
        else:
            raise ValueError("neznámé pole")
    return out


async def _ask(host: str) -> Found | None:
    reader, writer = await asyncio.open_connection(host, API_PORT)
    try:
        client = b"NEXYS Umbrela"
        hello = b"\x0a" + _varint(len(client)) + client + b"\x10\x01\x18\x0a"
        writer.write(_frame(_HELLO, hello) + _frame(_ASK_INFO))
        await writer.drain()
        while True:
            if await reader.readexactly(1) != b"\0":
                return None  # šifrované nebo úplně jiné zařízení
            size, kind = await _read_varint(reader), await _read_varint(reader)
            if size > _MAX_FRAME:
                return None
            data = await reader.readexactly(size)
            if kind != _DEVICE_INFO_REPLY:
                continue
            info = _texts(data)
            if not is_umbrela(info.get(8), info.get(2)) or not info.get(3):
                return None
            return Found(host, format_mac(info[3]), info.get(13) or info.get(2, ""), info.get(9, ""))
    finally:
        writer.close()


async def async_whois(host: str, timeout: float = 5) -> Found | None:
    """Zeptá se zařízení na dané adrese, jestli je Umbrela."""
    try:
        async with asyncio.timeout(timeout):
            return await _ask(host)
    except (OSError, TimeoutError, asyncio.IncompleteReadError, ValueError, IndexError):
        return None


async def _addresses(hass: HomeAssistant) -> list[str]:
    """Adresy k vyzkoušení: známá zařízení ESPHome a domácí síť po 256 adresách."""
    known: list[str] = []
    for domain in (DOMAIN, "esphome"):
        for entry in hass.config_entries.async_entries(domain):
            if host := entry.data.get(CONF_HOST):
                known.append(host)
    nets: set[ipaddress.IPv4Network] = set()
    own: set[str] = set()
    for adapter in await network.async_get_adapters(hass):
        if not adapter["enabled"]:
            continue
        for ip in adapter["ipv4"]:
            address = ipaddress.IPv4Address(ip["address"])
            if address.is_loopback or address.is_link_local or not address.is_private:
                continue
            own.add(str(address))
            prefix = max(24, ip["network_prefix"])
            nets.add(ipaddress.IPv4Network(f"{address}/{prefix}", strict=False))
    for net in sorted(nets):
        known.extend(str(a) for a in net.hosts())
    return [a for a in dict.fromkeys(known) if a not in own]


async def async_scan(hass: HomeAssistant, hosts: Iterable[str] | None = None) -> list[Found]:
    """Projde domácí síť a vrátí všechny radary, každý jednou."""
    limit = asyncio.Semaphore(64)

    async def probe(host: str) -> Found | None:
        async with limit:
            return await async_whois(host, 2)

    todo = list(hosts) if hosts is not None else await _addresses(hass)
    found: dict[str, Found] = {}
    for item in await asyncio.gather(*(probe(h) for h in todo)):
        if item:
            found.setdefault(item.mac, item)
    _LOGGER.debug("Prohledáno %d adres, radarů: %d", len(todo), len(found))
    return list(found.values())


async def async_relocate(hass: HomeAssistant, mac: str) -> str | None:
    """Najde radar podle MAC na nové adrese a uloží ji."""
    result = None
    for item in await async_scan(hass):
        for entry in hass.config_entries.async_entries(DOMAIN, include_ignore=False):
            if entry.data.get(CONF_MAC) != item.mac:
                continue
            if entry.data[CONF_HOST] != item.host:
                _LOGGER.info("%s má novou adresu %s", entry.title, item.host)
                hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_HOST: item.host})
            if item.mac == mac:
                result = item.host
    return result

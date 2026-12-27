"""Verze integrace: odkud je nainstalovaná a jestli je na GitHubu novější."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import re

from aiohttp import ClientError, ClientTimeout

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import REPOSITORY, VERSION


def numbers(version: object) -> tuple[int, ...] | None:
    """v0.6.2 -> (0, 6, 2), aby šly verze porovnat."""
    found = re.fullmatch(r"v?(\d+(?:\.\d+)*)", str(version or "").strip())
    return tuple(int(n) for n in found[1].split(".")) if found else None


class Release:
    """Jedna pro celý Home Assistant, ať je radarů kolik chce."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._listeners: set[Callable[[], None]] = set()
        self.latest: str | None = None

    @property
    def newer(self) -> bool | None:
        """Je k dispozici novější verze? None, dokud se to neví."""
        latest = numbers(self.latest)
        return None if latest is None else latest > numbers(VERSION)

    @property
    def source(self) -> str:
        """HACS jen tehdy, když běžící verzi opravdu stáhl on."""
        try:
            data = self._hass.data["hacs"].repositories.get_by_full_name(REPOSITORY).data
            if not data.installed:
                return "manual"
            stored = numbers(data.installed_version)
        except (KeyError, AttributeError):
            return "manual"
        # Starší číslo v HACS znamená, že soubory potom někdo přepsal ručně
        return "manual" if stored is not None and stored < numbers(VERSION) else "hacs"

    @callback
    def listen(self, update: Callable[[], None]) -> Callable[[], None]:
        """Hlásit změny. Vrací odhlášení."""
        self._listeners.add(update)
        return lambda: self._listeners.discard(update)

    async def async_check(self, _now=None) -> None:
        """Zeptá se GitHubu na poslední vydání. Bez internetu zůstane, co se vědělo."""
        try:
            async with async_get_clientsession(self._hass).get(
                f"https://api.github.com/repos/{REPOSITORY}/releases/latest", timeout=ClientTimeout(total=15)
            ) as answer:
                tag = (await answer.json()).get("tag_name") if answer.status == 200 else None
            if numbers(tag):
                self.latest = tag.removeprefix("v")
        except (ClientError, asyncio.TimeoutError, ValueError, AttributeError):
            pass
        self.refresh()

    @callback
    def refresh(self, _event=None) -> None:
        """Přepíše stav entit."""
        for update in list(self._listeners):
            update()

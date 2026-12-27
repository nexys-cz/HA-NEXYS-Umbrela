"""Verze integrace: odkud je nainstalovaná a jestli je na GitHubu novější."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
import re

from aiohttp import ClientError, ClientTimeout

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import REPOSITORY, VERSION

_LOGGER = logging.getLogger(__name__)


def numbers(version: object) -> tuple[int, ...] | None:
    """v0.6.2 -> (0, 6, 2), aby šly verze porovnat."""
    found = re.fullmatch(r"v?(\d+(?:\.\d+)*)", str(version or "").strip())
    return tuple(int(n) for n in found[1].split(".")) if found else None


class Release:
    """Jedna pro celý Home Assistant, ať je radarů kolik chce."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._listeners: set[Callable[[], None]] = set()
        self._told: str | None = None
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

    async def async_check(self, _now=None, again: bool = False) -> bool:
        """Zeptá se GitHubu na poslední vydání. Bez internetu zůstane, co se vědělo."""
        tag = None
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
        if self.newer and (again or self._told != self.latest):
            await self._tell_hacs()
        return numbers(tag) is not None

    async def _tell_hacs(self) -> None:
        """HACS kontroluje vlastní repozitáře jednou za 48 hodin. Tohle je totéž, co jeho „Aktualizovat informace“."""
        try:
            hacs = self._hass.data["hacs"]
            repository = hacs.repositories.get_by_full_name(REPOSITORY)
            if repository is None or not repository.data.installed:
                return
            await repository.update_repository(ignore_issues=True, force=True)
            await hacs.data.async_write()
            hacs.coordinators[repository.data.category].async_update_listeners()
            self._told = self.latest
        except KeyError:
            return
        except Exception as err:  # noqa: BLE001 - cizí doplněk, jeho chyba nesmí nic zastavit
            _LOGGER.debug("HACS se nepodařilo obnovit: %s", err)

    @callback
    def refresh(self, _event=None) -> None:
        """Přepíše stav entit."""
        for update in list(self._listeners):
            update()

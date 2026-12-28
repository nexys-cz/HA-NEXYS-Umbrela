"""Verze integrace: odkud je nainstalovaná a jestli je na GitHubu novější."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
import re
from typing import Any

from aiohttp import ClientError, ClientTimeout

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import OLD_REPOSITORY, REPOSITORY, VERSION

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

    def _store(self) -> tuple[str, Any]:
        """Marketplace je součástí Home Assistantu od 2026.11, do té doby byl HACS zvlášť."""
        if entries := self._hass.config_entries.async_loaded_entries("marketplace"):
            return "marketplace", entries[0].runtime_data
        return "hacs", self._hass.data.get("hacs")

    @staticmethod
    def _find(store: Any) -> Any:
        """Repozitář v obchodě pod novým názvem, nebo pod starým, když ho obchod ještě nepřepsal."""
        get = store.repositories.get_by_full_name
        return get(REPOSITORY) or get(OLD_REPOSITORY)

    @property
    def source(self) -> str:
        """Marketplace nebo HACS jen tehdy, když běžící verzi opravdu stáhl."""
        name, store = self._store()
        try:
            data = self._find(store).data
            if not data.installed:
                return "manual"
            stored = numbers(data.installed_version)
        except AttributeError:
            return "manual"
        # Starší číslo znamená, že soubory potom někdo přepsal ručně
        return "manual" if stored is not None and stored < numbers(VERSION) else name

    @callback
    def listen(self, update: Callable[[], None]) -> Callable[[], None]:
        """Hlásit změny. Vrací odhlášení."""
        self._listeners.add(update)
        return lambda: self._listeners.discard(update)

    async def async_check(self, _now=None, again: bool = False) -> bool:
        """Zeptá se GitHubu na poslední vydání. Bez internetu zůstane, co se vědělo."""
        tag = None
        try:
            # Přesměruje na stránku posledního vydání. API má limit 60 dotazů za hodinu na celou domácnost.
            for name in (REPOSITORY, OLD_REPOSITORY):
                async with async_get_clientsession(self._hass).get(
                    f"https://github.com/{name}/releases/latest", allow_redirects=False, timeout=ClientTimeout(total=15)
                ) as answer:
                    tag = answer.headers.get("Location", "").rpartition("/releases/tag/")[2]
                if numbers(tag):
                    break
            if numbers(tag):
                self.latest = tag.removeprefix("v")
        except (ClientError, asyncio.TimeoutError):
            pass
        self.refresh()
        if self.newer and (again or self._told != self.latest):
            await self._tell_store()
        return numbers(tag) is not None

    async def _tell_store(self) -> None:
        """Marketplace i HACS kontrolují přidané repozitáře jednou za 48 hodin. Tohle je totéž, co jejich ruční obnovení."""
        name, store = self._store()
        if store is None:
            return
        try:
            repository = self._find(store)
            if repository is None or not repository.data.installed:
                return
            await repository.update_repository(ignore_issues=True, force=True)
            await store.data.async_write()
            store.coordinators[repository.data.category].async_update_listeners()
            self._told = self.latest
        except Exception as err:  # noqa: BLE001 - cizí kód, jeho chyba nesmí nic zastavit
            _LOGGER.debug("%s se nepodařilo obnovit: %s", name, err)

    @callback
    def refresh(self, _event=None) -> None:
        """Přepíše stav entit."""
        for update in list(self._listeners):
            update()

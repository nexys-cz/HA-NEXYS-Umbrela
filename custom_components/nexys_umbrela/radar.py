"""Spojení s jedním radarem.

Stavy posílá radar sám (/events). Polohy osob se čtou, jen když se někdo
v Home Assistantu dívá na mapu, aby radar neměl zbytečnou práci.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import contextlib
import json
import logging
import math
import time
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from .const import CONF_LINKS, CONF_MAC, CONF_ROOM, CONF_SHOW, CONF_WEATHER, DOMAIN, LOST_SECONDS, PAGE_SECONDS, PEOPLE_SECONDS, PLAN_SECONDS, ROOMS_SECONDS, ROOMS_VIEWED, SILENCE_SECONDS, SUN, VERSION
from .discovery import async_relocate, async_whois
from .plan import complete, devices, match, revision, seats, title, views, zone_names
from .rooms import MAIN, Room, Rooms, hub_id, listed, subentry

_LOGGER = logging.getLogger(__name__)

COUNT = "sensor/LD6001A - pocet osob"
SURE = "sensor/LD6001A - pocet osob jiste"
ORIENTATION = "select/Radar - orientace mapy"
# otisk výkresu|obsazené zóny|obsazená sezení, nebo otisk|? když radar mlčí
BUSY = "text_sensor/Obsazena mista"
FIRMWARE = "text_sensor/Verze firmware"
SIDES = {"u": "nahoru", "d": "dolu", "l": "vlevo", "r": "vpravo"}
DRAWN = ("number/Mistnost - ", "number/Radar - montazni vyska", "number/Zona ", "switch/Zona ", BUSY, ORIENTATION)
NEEDED = {COUNT, ORIENTATION, *(f"number/Mistnost - {s}" for s in SIDES.values())}


def places_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, dict[str, Any]]]:
    """Která čidla patří kterým kusům nábytku; musí přežít restart."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}")


def seat_rooms_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Totéž pro místnosti, ze kterých se radar přepnul jinam."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}.seats")


class Radar:
    """Jeden radar Umbrela."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.mac: str = entry.data[CONF_MAC]
        self.online = False
        self.version = ""
        self.states: dict[str, Any] = {}
        self.plan = ""
        self.places: dict[str, dict[str, Any]] = {}  # číslo čidla -> kusy, název, pořadí
        self.drawn = False  # výkres obsahuje čísla kusů
        self.busy_seats: set[int] | None = None
        self.busy_zones: set[int] | None = None
        self._store = places_store(hass, entry.entry_id)
        self._seat_store = seat_rooms_store(hass, entry.entry_id)
        self._seats: dict[str, Any] = {}  # čidla sezení místností, kde radar teď není
        self._plan_due = asyncio.Event()
        self._plan_rev = 0
        self.zone_names: dict[int, str] = {}
        self.people: list[list[int]] = []
        self.map_wrong = False
        self.people_ok = False
        self._page = ""
        self._page_version = ""
        self._page_lock = asyncio.Lock()
        self._boot = 0
        self._ready = asyncio.Event()
        self._listeners: set[Callable[[], None]] = set()
        self._viewers: set[Callable[[], None]] = set()  # mapa s osobami
        self._guests: set[Callable[[], None]] = set()   # mapa místnosti bez radaru
        self.rooms: dict[str, Room] = {MAIN: Room(MAIN)}
        self.rooms_read = False  # radar seznam místností opravdu poslal
        self.rooms_known = Rooms(hass, entry, self)
        self._rooms_due = asyncio.Event()
        self._look = asyncio.Event()
        self._http = async_get_clientsession(hass)
        self._lost_since = time.monotonic()
        self._tasks: list[asyncio.Task[None]] = []

    @property
    def host(self) -> str:
        """Adresa radaru, po změně IP hned nová."""
        return self.entry.data[CONF_HOST]

    # ---- spuštění -------------------------------------------------------
    async def async_start(self) -> bool:
        """Ověří, že je na adrese správný radar, a začne poslouchat."""
        who = await async_whois(self.host)
        if who is not None and who.mac != self.mac:
            return False
        if who is not None:
            self.version = who.version
        self.places = await self._store.async_load() or {}
        self._seats = await self._seat_store.async_load() or {}
        if not await self._read_plan():
            return False
        await self.rooms_known.async_load()
        await self.async_read_rooms(sync=False)
        for name, job in (("stavy", self._events()), ("vykres", self._plans()), ("osoby", self._dots()), ("mistnosti", self._follow_rooms())):
            self._tasks.append(self.entry.async_create_background_task(self.hass, job, f"nexys_umbrela {name} {self.host}"))
        try:
            async with asyncio.timeout(15):
                await self._ready.wait()
        except TimeoutError:
            self.stop()
            return False
        if BUSY not in self.states:
            await asyncio.sleep(1)  # může přijít o chvilku později
        if BUSY not in self.states or not self.drawn and complete(self.plan):
            _LOGGER.warning("%s: čidla sezení a zón potřebují v radaru firmware 0.9.8 nebo novější", self.entry.title)
        return True

    @callback
    def stop(self) -> None:
        """Ukončí spojení."""
        for task in self._tasks:
            task.cancel()
        self._tasks.clear()

    # ---- odběratelé -----------------------------------------------------
    @callback
    def listen(self, update: Callable[[], None]) -> Callable[[], None]:
        """Entity: zavolat při změně stavu."""
        self._listeners.add(update)
        return lambda: self._listeners.discard(update)

    @callback
    def watch(self, update: Callable[[], None], key: str = MAIN) -> Callable[[], None]:
        """Mapa: zavolat i při pohybu osob. V místnosti bez radaru osoby nejsou, tak se nečtou."""
        if key != MAIN:
            self._guests.add(update)
            self._rooms_due.set()
            return lambda: self._guests.discard(update)
        self._viewers.add(update)
        self._look.set()

        @callback
        def stop() -> None:
            self._viewers.discard(update)
            if not self._viewers:
                self._look.clear()

        return stop

    @callback
    def _changed(self) -> None:
        for update in [*self._listeners, *self._viewers, *self._guests]:
            update()

    @callback
    def _set_online(self, online: bool) -> None:
        if online == self.online:
            return
        self.online = online
        if online:
            if FIRMWARE not in self.states:  # starý program verzi nehlásí, po restartu může mít novou stránku
                self._boot += 1
                self._page = ""
            self._rooms_due.set()
        else:
            self._lost_since = time.monotonic()
            self.people, self.people_ok = [], False
        _LOGGER.info("%s je %s", self.entry.title, "připojený" if online else "nedostupný")
        self._changed()

    # ---- čtení z radaru -------------------------------------------------
    @property
    def first_room(self) -> str:
        """Místnost, kde radar visel, když ho integrace poznala."""
        return str(self._seats.get("first", ""))

    async def _get(self, path: str, seconds: float = 6) -> aiohttp.ClientResponse:
        reply = await self._http.get(f"http://{self.host}{path}", timeout=aiohttp.ClientTimeout(total=seconds))
        reply.raise_for_status()
        return reply

    async def _read_plan(self) -> bool:
        try:
            raw = await (await self._get("/umbrela/vykres")).read()
        except (aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.debug("%s: výkres nejde přečíst: %s", self.host, err)
            return False
        text = raw.decode("utf-8", "replace")
        if text != self.plan:
            # Radar se mohl přepnout do jiné místnosti, čidla sezení pak patří jí
            if (room := await self._main_uid()) is None:
                return False
            self.plan, self._plan_rev = text, revision(raw)
            if complete(text):
                self.zone_names = zone_names(text)
            # Neúplný výkres nic nemaže, čidla zůstanou podle posledního celého
            now = seats(text)
            self.drawn = now is not None
            if now is not None:
                known = self._seats.setdefault("rooms", {})
                first = self._seats.setdefault("first", room)
                if room != self._seats.get("now", room):
                    known[self._seats["now"]] = self.places
                    self.places = known.pop(room, {})
                changed = self._seats.get("now") != room
                self._seats["now"] = room
                # Čísla kusů se v různých místnostech opakují, čidla ne
                if (places := match(self.places, now, "" if room == first else f"{room}_")) != self.places or changed:
                    self.places = places
                    await self._store.async_save(places)
                    await self._seat_store.async_save(self._seats)
            self._changed()
        return True

    async def _main_uid(self) -> str | None:
        """Číslo místnosti, kde radar visí. Prázdné = firmware před 0.11.0, None = radar neodpověděl."""
        try:
            data = await (await self._get("/umbrela/mistnosti")).json(content_type=None)
            return next(str(int(r["uid"])) for r in data["rooms"] if not int(r["id"]))
        except aiohttp.ClientResponseError as err:
            return "" if err.status == 404 else None
        except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, TypeError, StopIteration):
            return None

    async def async_read_rooms(self, sync: bool = True) -> list[str]:
        """Načte místnosti; výkres jen u těch, které se změnily. Vrátí názvy nově přidaných."""
        try:
            now = listed(await (await self._get("/umbrela/mistnosti")).json(content_type=None))
            for key, room in now.items():
                old = self.rooms.get(key)
                if key == MAIN:
                    continue
                if old is not None and old.text and old.rev == room.rev:
                    room.text = old.text
                    continue
                text = (await (await self._get(f"/umbrela/mistnost?id={room.id}")).read()).decode("utf-8", "replace")
                if not room.holds(text):
                    raise ValueError("místnost se mezitím změnila")
                room.text = text
        except aiohttp.ClientResponseError as err:
            if err.status != 404 or "/umbrela/mistnosti" not in str(err.request_info.url):
                _LOGGER.debug("%s: místnosti nejdou přečíst: %s", self.host, err)
            return []  # 404: firmware před 0.11.0 zná jen místnost s radarem
        except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, TypeError) as err:
            _LOGGER.debug("%s: místnosti nejdou přečíst: %s", self.host, err)
            return []
        changed, self.rooms, self.rooms_read = now != self.rooms, now, True
        added = self.rooms_known.sync() if sync else []
        if changed:
            self._changed()
        return added

    async def _follow_rooms(self) -> None:
        while True:
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(ROOMS_VIEWED if self._guests else ROOMS_SECONDS):
                    await self._rooms_due.wait()
            self._rooms_due.clear()
            if self.online and self.entry.state is ConfigEntryState.LOADED:
                await self.async_read_rooms()

    async def async_page(self) -> str:
        """Stránka radaru, kterou karta ukazuje."""
        async with self._page_lock:  # víc karet najednou, jedno stažení
            if not self._page:
                # Stránka je velká, na slabší Wi-Fi to chvíli trvá
                boot, page = self._boot, await (await self._get("/radar", PAGE_SECONDS)).text("utf-8", "replace")
                if boot != self._boot:
                    return page
                self._page = page
            return self._page

    async def async_history(self) -> list[list[Any]]:
        """Příchody a odchody, nejnovější první: čas, číslo osoby, počet potom, co se stalo a kudy (cm od radaru, od programu 0.22.0)."""
        data = await (await self._get("/umbrela/historie")).json(content_type=None)
        now = time.time()
        return [[round(now - e[0] / 1000), e[1], e[4], e[5], *e[6:8]] for e in data["e"]]

    async def _plans(self) -> None:
        while True:
            # Změnu výkresu hlásí radar sám, pravidelné čtení je jen pojistka
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(PLAN_SECONDS):
                    await self._plan_due.wait()
            self._plan_due.clear()
            if self.online:
                await self._read_plan()

    async def _dots(self) -> None:
        fails = 0
        while True:
            await self._look.wait()
            try:
                data = await (await self._get("/umbrela/osoby")).json(content_type=None)
                ok = data["age"] < 8000
                people = [list(p) for p in data["p"]] if ok else []
                wrong, fails = bool(data["off"]), 0
            except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, TypeError):
                fails += 1
                if fails < 4:
                    await asyncio.sleep(PEOPLE_SECONDS)
                    continue
                ok, people, wrong = False, [], False
            if (ok, people, wrong) != (self.people_ok, self.people, self.map_wrong):
                self.people_ok, self.people, self.map_wrong = ok, people, wrong
                for update in list(self._viewers):
                    update()
            await asyncio.sleep(PEOPLE_SECONDS)

    async def _events(self) -> None:
        wait = 2
        while True:
            try:
                await self._stream()
                wait = 2
            except (aiohttp.ClientError, TimeoutError, OSError, ValueError) as err:
                _LOGGER.debug("%s: spojení skončilo: %s", self.host, err or type(err).__name__)
            self._set_online(False)
            if time.monotonic() - self._lost_since > LOST_SECONDS:
                self._lost_since = time.monotonic() + 600  # další hledání nejdřív za chvíli
                await async_relocate(self.hass, self.mac)
            await asyncio.sleep(wait)
            wait = min(30, wait * 2)

    async def _stream(self) -> None:
        limits = aiohttp.ClientTimeout(total=None, connect=8, sock_read=SILENCE_SECONDS)
        async with self._http.get(f"http://{self.host}/events", timeout=limits) as reply:
            reply.raise_for_status()
            event, data = "", []
            async for raw in reply.content:
                line = raw.decode("utf-8", "replace").rstrip("\r\n")
                if line.startswith("event:"):
                    event = line[6:].strip()
                elif line.startswith("data:"):
                    data.append(line[5:].lstrip())
                elif not line:
                    if event == "state" and data:
                        self._take("\n".join(data))
                    event, data = "", []

    @callback
    def _take(self, text: str) -> None:
        if "/Cil " in text[:40]:  # souřadnice cílů chodí pořád a nejsou potřeba
            return
        try:
            state = json.loads(text)
            key = state["id"]
        except (ValueError, KeyError, TypeError):
            return
        value = state.get("value")
        if key.startswith("select/"):
            value = state.get("state", value)
        changed = key not in self.states or self.states[key] != value
        self.states[key] = value
        if changed and key == BUSY:
            self._take_busy(str(value))
        elif changed and key == FIRMWARE and value:
            self._take_version(str(value))
        if not self.online and NEEDED <= self.states.keys():
            self._ready.set()
            self._set_online(True)
        elif changed and self.online and not key.startswith(("sensor/Uptime", "sensor/WiFi", "sensor/Teplota", "sensor/LD6001A - RX", "sensor/LD6001A - platne")):
            self._changed()

    @property
    def firmware(self) -> str:
        """Verze na stránce zařízení."""
        return f"{self.version or '?'} (integrace {VERSION})"

    @callback
    def _take_version(self, version: str) -> None:
        """Po nahrání nového firmwaru přepíše verzi i bez restartu Home Assistantu."""
        if version != self._page_version:  # nový program má i novou stránku
            self._page_version, self._page = version, ""
            self._boot += 1
        self.version = version
        registry = dr.async_get(self.hass)
        device = registry.async_get_device_by_identifier((DOMAIN, hub_id(self.mac)), self.entry.entry_id)
        if device is not None and device.sw_version != self.firmware:
            registry.async_update_device(device.id, sw_version=self.firmware)

    @callback
    def _take_busy(self, text: str) -> None:
        part = text.split("|")
        try:
            if len(part) == 3:
                self.busy_zones, self.busy_seats = ({int(n) for n in p.split(",") if n} for p in part[1:])
            else:
                self.busy_zones = self.busy_seats = None
            if int(part[0]) != self._plan_rev:
                self._plan_due.set()
        except ValueError:
            self.busy_zones = self.busy_seats = None

    # ---- hodnoty --------------------------------------------------------
    def number(self, key: str) -> float | None:
        """Číslo, nebo None, když ho radar nezná."""
        try:
            value = float(self.states.get(key))
        except (TypeError, ValueError):
            return None
        return value if math.isfinite(value) else None

    def count(self, key: str) -> int | None:
        """Počet osob."""
        value = self.number(key)
        return None if value is None else int(value)

    def zone_on(self, zone: int) -> bool | None:
        """Je zóna zapnutá? None = radar to ještě neřekl."""
        value = self.states.get(f"switch/Zona {zone} povolena")
        return None if value is None else bool(value)

    def zone_name(self, zone: int) -> str:
        """Název zóny. Když se stejně jmenuje i nábytek, rozliší se."""
        name = self.zone_names.get(zone) or f"Zóna {zone}"
        return f"{name} (zóna)" if name.casefold() in {title(p).casefold() for p in self.places.values()} else name

    @callback
    def refresh(self) -> None:
        """Změnilo se propojení v nastavení, ukázat hned."""
        self._changed()

    def plan_of(self, key: str) -> str:
        """Výkres místnosti."""
        if key == MAIN:
            return self.plan
        room = self.rooms.get(key)
        return room.plan if room else ""

    def scene(self, key: str = MAIN) -> dict[str, Any] | None:
        """Vše, co stránka radaru potřebuje k nakreslení místnosti. None = místnost v Home Assistantu není."""
        room, sub = self.rooms.get(key), subentry(self.entry, key)
        if room is None or sub is None:
            return None
        plan = self.plan_of(key)
        chosen, show = sub.data.get(CONF_LINKS, {}), sub.data.get(CONF_SHOW, {})
        links = {d.key: chosen[d.key] for d in devices(plan) if d.key in chosen} if chosen else {}
        scene = {
            "title": sub.title,
            "online": self.online,
            "boot": self._boot,
            "plan": plan,
            "states": {k: v for k, v in self.states.items() if k.startswith(DRAWN)} if key == MAIN else {},
            "links": links,
            "show": {k: v for k, v in show.items() if k in links},
            "room": sub.data.get(CONF_ROOM, {}),
        }
        if outside := self._outside(views(plan)):
            scene["outside"] = outside
        if key != MAIN:
            scene["guest"] = {"id": room.id, "text": room.text}
        return scene

    def _outside(self, wanted: int) -> dict[str, str]:
        """Entity pro výhled z oken. Jediná předpověď se použije sama, z více si uživatel vybere v nastavení Umbrely."""
        out = {"sun": SUN} if wanted & 1 else {}
        if wanted & 2:
            weather = self.entry.options.get(CONF_WEATHER)
            if not weather and len(known := self.hass.states.async_entity_ids("weather")) == 1:
                weather = known[0]
            if weather:
                out["weather"] = weather
        return out

    def dots(self, key: str = MAIN) -> dict[str, Any]:
        """Osoby na mapě."""
        if key != MAIN:
            return {"ok": True, "off": False, "p": []}
        return {"ok": self.people_ok, "off": self.map_wrong, "p": self.people}

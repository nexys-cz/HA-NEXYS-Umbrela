"""Obsazená místnost, místa k sezení a zóny."""

from __future__ import annotations

from homeassistant.components.binary_sensor import DOMAIN as PLATFORM, BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, VERSION
from .entity import ReleaseEntity, UmbrelaEntity
from .plan import title
from .radar import COUNT, Radar
from .rooms import MAIN, subentry

ICONS = (
    (("Vana", "vana", "Vany", "vany"), "mdi:bathtub"),
    (("prch",), "mdi:shower"),
    (("áchod", "achod", "oalet", "WC", "wc"), "mdi:toilet"),
    (("ostel", "ůžko", "uzko"), "mdi:bed"),
    (("auč", "auc", "ohovk", "edačk", "edack"), "mdi:sofa"),
    (("idle", "tolič", "tolic"), "mdi:chair-rolling"),
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Čidla podle výkresu: přidají se, přejmenují i smažou sama."""
    radar: Radar = entry.runtime_data
    registry = er.async_get(hass)
    home = subentry(entry, MAIN).subentry_id
    known: dict[str, _Drawn] = {}
    cleaned: set[str] = set()

    @callback
    def remove(key: str) -> None:
        known.pop(key, None)
        if entity_id := registry.async_get_entity_id(PLATFORM, DOMAIN, f"{radar.mac}_{key}"):
            registry.async_remove(entity_id)

    @callback
    def clean() -> None:
        """Čidla z minula, která už ve výkresu nejsou, a čidla z integrace před 0.4.6."""
        for item in er.async_entries_for_config_entry(registry, entry.entry_id):
            key = item.unique_id.removeprefix(f"{radar.mac}_")
            if item.domain == PLATFORM and key not in known and (
                    key.startswith("seat_") or key.startswith("misto_") and key.removeprefix("misto_") not in radar.places):
                registry.async_remove(item.entity_id)

    @callback
    def follow() -> None:
        # Dřív než přibudou nová, aby po starých převzala i označení
        if radar.drawn and "drawn" not in cleaned:
            cleaned.add("drawn")
            clean()
        wanted = {f"misto_{place}": place for place in radar.places}
        for key in [k for k in known if k.startswith("misto_") and k not in wanted]:
            remove(key)
        new: list[_Drawn] = [SeatSensor(radar, place) for key, place in wanted.items() if key not in known]
        for zone in range(1, 5):
            key, on = f"zone_{zone}", radar.zone_on(zone)
            if on and key not in known:
                new.append(ZoneSensor(radar, zone))
                cleaned.discard(key)
            elif on is False and key not in cleaned:
                cleaned.add(key)
                remove(key)
        for sensor in known.values():
            sensor.rename(registry)
        for sensor in new:
            known[sensor.key] = sensor
        if new:
            add(new, config_subentry_id=home)

    add([RoomSensor(radar, "occupied")], config_subentry_id=home)
    add([UpdateSensor(radar, hass.data[DOMAIN]["release"], "integration_update")])
    follow()
    entry.async_on_unload(radar.listen(follow))


class _Occupancy(UmbrelaEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.OCCUPANCY


class RoomSensor(_Occupancy):
    """Je v místnosti někdo?"""

    _attr_translation_key = "occupied"

    @property
    def is_on(self) -> bool | None:
        """Alespoň jedna osoba."""
        count = self.radar.count(COUNT)
        return None if count is None else count > 0


class UpdateSensor(ReleaseEntity, BinarySensorEntity):
    """Je na GitHubu novější verze integrace?"""

    _attr_device_class = BinarySensorDeviceClass.UPDATE

    @property
    def is_on(self) -> bool | None:
        """Neznámé, dokud GitHub neodpoví."""
        return self.release.newer

    @property
    def extra_state_attributes(self) -> dict[str, str | None]:
        """Obě verze."""
        return {"installed_version": VERSION, "latest_version": self.release.latest}


class _Drawn(_Occupancy):
    """Čidlo, které existuje a jmenuje se podle výkresu."""

    def __init__(self, radar: Radar, key: str) -> None:
        super().__init__(radar, key)
        self.key = key
        self._attr_name = self.title()

    def title(self) -> str:
        """Název podle výkresu."""
        raise NotImplementedError

    @callback
    def rename(self, registry: er.EntityRegistry) -> None:
        """Převezme nový název z výkresu. Název, který dal uživatel v HA, má přednost."""
        name = self.title()
        if name == self._attr_name:
            return
        self._attr_name = name
        if entity_id := registry.async_get_entity_id(PLATFORM, DOMAIN, self.unique_id):
            registry.async_update_entity(entity_id, original_name=name)


class SeatSensor(_Drawn):
    """Sedí nebo leží tam někdo?"""

    def __init__(self, radar: Radar, place: str) -> None:
        self._place = place
        self._last = title(radar.places[place])
        super().__init__(radar, f"misto_{place}")

    def title(self) -> str:
        """Název podle popisku, stejné názvy mají číslo."""
        if place := self.radar.places.get(self._place):
            self._last = title(place)
        return self._last

    @property
    def icon(self) -> str:
        """Ikona podle názvu."""
        return next((icon for words, icon in ICONS if any(w in self._last for w in words)), "mdi:seat")

    @property
    def available(self) -> bool:
        """Jen dokud je nábytek ve výkresu."""
        return super().available and self._place in self.radar.places

    @property
    def is_on(self) -> bool | None:
        """Je na některém kusu někdo?"""
        busy = self.radar.busy_seats
        return None if busy is None else not busy.isdisjoint(self.radar.places.get(self._place, {}).get("ids", ()))


class ZoneSensor(_Drawn):
    """Je v zóně někdo?"""

    _attr_icon = "mdi:select-marker"

    def __init__(self, radar: Radar, zone: int) -> None:
        self._zone = zone
        super().__init__(radar, f"zone_{zone}")

    def title(self) -> str:
        """Název z výkresu."""
        return self.radar.zone_name(self._zone)

    @property
    def is_on(self) -> bool | None:
        """Stav z radaru."""
        busy = self.radar.busy_zones
        return None if busy is None else self._zone in busy

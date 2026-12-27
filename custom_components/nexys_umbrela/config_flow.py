"""Přidání radaru: ohlásí se sám, najde se prohledáním sítě, nebo se zadá adresa."""

from __future__ import annotations

import asyncio
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import SOURCE_INTEGRATION_DISCOVERY, ConfigEntry, ConfigEntryState, ConfigFlow, ConfigFlowResult, ConfigSubentryFlow, OptionsFlow, SubentryFlowResult
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr, discovery_flow, selector
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .const import CONF_AREA, CONF_LINKS, CONF_MAC, CONF_ROOM, CONF_SHOW, CONF_WEATHER, DOMAIN, ROOM_CLIMATE, ROOM_OTHER, ROOM_VALUES
from .discovery import Found, async_scan, async_whois, is_umbrela
from .plan import Device, devices
from .rooms import MAIN, ROOM, card_id

MANUAL = "manual"


class UmbrelaConfigFlow(ConfigFlow, domain=DOMAIN):
    """Průvodce přidáním."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Společné nastavení přidané Umbrely."""
        return UmbrelaOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, config_entry: ConfigEntry) -> dict[str, type[ConfigSubentryFlow]]:
        """Místnosti pod Umbrelou."""
        return {ROOM: RoomFlow}

    def __init__(self) -> None:
        self._found: Found | None = None
        self._list: dict[str, Found] = {}
        self._scan: asyncio.Task[list[Found]] | None = None

    # ---- radar se našel sám ---------------------------------------------
    async def async_step_zeroconf(self, discovery_info: ZeroconfServiceInfo) -> ConfigFlowResult:
        """Radar se ohlásil v síti."""
        props = discovery_info.properties
        node = discovery_info.name.split(".")[0]
        host = next((str(ip) for ip in discovery_info.ip_addresses if ip.version == 4), None)
        if host is None or not props.get("mac") or not is_umbrela(props.get("project_name"), node):
            return self.async_abort(reason="not_umbrela")
        found = Found(host, format_mac(props["mac"]), props.get("friendly_name") or node, props.get("project_version", ""))
        return await self._offer(found)

    async def async_step_integration_discovery(self, discovery_info: dict[str, Any]) -> ConfigFlowResult:
        """Radar našlo prohledání sítě."""
        return await self._offer(Found(discovery_info[CONF_HOST], discovery_info[CONF_MAC], discovery_info[CONF_NAME]))

    async def _offer(self, found: Found) -> ConfigFlowResult:
        await self.async_set_unique_id(found.mac)
        self._abort_if_unique_id_configured(updates={CONF_HOST: found.host})
        self._found = found
        self.context["title_placeholders"] = {"name": found.label}
        return await self.async_step_confirm()

    # ---- přidání ručně --------------------------------------------------
    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Nejdřív prohledá síť."""
        if self._scan is None:
            self._scan = self.hass.async_create_task(async_scan(self.hass), eager_start=False)
        if not self._scan.done():
            return self.async_show_progress(step_id="user", progress_action="scan", progress_task=self._scan)
        done = self._async_current_ids()
        self._list = {f.mac: f for f in self._scan.result() if f.mac not in done}
        return self.async_show_progress_done(next_step_id="pick" if self._list else "manual")

    async def async_step_pick(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Výběr z nalezených radarů."""
        if user_input is not None:
            choice = user_input["radar"]
            if choice == MANUAL:
                return await self.async_step_manual()
            # Ostatní nalezené nabídnout mezi objevenými zařízeními
            for mac, item in self._list.items():
                if mac != choice:
                    discovery_flow.async_create_flow(
                        self.hass, DOMAIN, context={"source": SOURCE_INTEGRATION_DISCOVERY},
                        data={CONF_HOST: item.host, CONF_MAC: mac, CONF_NAME: item.label},
                    )
            return await self._chosen(self._list[choice])
        options = [selector.SelectOptionDict(value=m, label=f"{f.label} ({f.host})") for m, f in self._list.items()]
        options.append(selector.SelectOptionDict(value=MANUAL, label="Zadat IP adresu"))
        return self.async_show_form(
            step_id="pick",
            data_schema=vol.Schema({
                vol.Required("radar", default=options[0]["value"]): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.LIST)
                )
            }),
        )

    async def async_step_manual(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """IP adresa ručně."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip().removeprefix("http://").split("/")[0]
            if found := await async_whois(host):
                return await self._chosen(found)
            errors["base"] = "not_found"
        schema = self.add_suggested_values_to_schema(vol.Schema({vol.Required(CONF_HOST): str}), user_input)
        return self.async_show_form(step_id="manual", data_schema=schema, errors=errors)

    async def _chosen(self, found: Found) -> ConfigFlowResult:
        await self.async_set_unique_id(found.mac, raise_on_progress=False)
        self._abort_if_unique_id_configured(updates={CONF_HOST: found.host})
        self._found = found
        return await self.async_step_confirm()

    # ---- název a místnost -----------------------------------------------
    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Název a místnost."""
        found = self._found
        assert found is not None
        if user_input is not None:
            data = {CONF_HOST: found.host, CONF_MAC: found.mac}
            if area := user_input.get(CONF_AREA):
                data[CONF_AREA] = area
            return self.async_create_entry(title=user_input[CONF_NAME].strip() or found.label, data=data)
        return self.async_show_form(
            step_id="confirm",
            data_schema=vol.Schema({
                vol.Required(CONF_NAME, default=found.label): str,
                vol.Optional(CONF_AREA): selector.AreaSelector(),
            }),
            description_placeholders={"name": found.label, "host": found.host, "mac": found.mac},
        )


# Entity, které dávají u daného kusu smysl. None = cokoli.
DOMAINS = {
    "light": ["light", "switch", "input_boolean"],
    "tv": ["media_player", "remote", "switch", "input_boolean"],
    "heater": ["climate", "water_heater", "switch", "input_boolean", "binary_sensor", "sensor"],
    "ac": ["climate", "water_heater", "fan", "switch", "input_boolean", "binary_sensor"],
    "gate": ["cover", "binary_sensor"],
    "vacuum": ["vacuum", "switch", "binary_sensor", "sensor"],
    "window": ["binary_sensor", "sensor"],
    "cover": ["cover"],
}
# Co jde ukázat podle druhu entity, stav jde vždy
SHOWN = {
    "light": ["brightness"],
    "climate": ["target", "current"],
    "water_heater": ["target", "current"],
    "media_player": ["media_title"],
    "cover": ["position"],
}


class UmbrelaOptionsFlow(OptionsFlow):
    """Společné nastavení Umbrely. Co patří místnosti, nastavuje se u ní."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Adresa radaru a přehled místností."""
        entry, errors = self.config_entry, {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip().removeprefix("http://").split("/")[0]
            if host != entry.data[CONF_HOST]:
                found = await async_whois(host)
                if found is None:
                    errors["base"] = "not_found"
                elif found.mac != entry.data[CONF_MAC]:
                    errors["base"] = "other_radar"
                else:
                    self.hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_HOST: host})
                    self.hass.config_entries.async_schedule_reload(entry.entry_id)
            if not errors:
                options = {k: v for k, v in entry.options.items() if k != CONF_WEATHER}
                if weather := user_input.get(CONF_WEATHER):
                    options[CONF_WEATHER] = weather
                return self.async_create_entry(data=options)
        radar = entry.runtime_data if entry.state is ConfigEntryState.LOADED else None
        rooms = [s for s in entry.subentries.values() if s.subentry_type == ROOM]
        rooms.sort(key=lambda s: (s.unique_id != MAIN, s.title.casefold()))
        schema = vol.Schema({
            vol.Required(CONF_HOST): str,
            vol.Optional(CONF_WEATHER): selector.EntitySelector(selector.EntitySelectorConfig(domain="weather")),
        })
        known = self.hass.states.async_entity_ids("weather")
        now = {CONF_HOST: entry.data[CONF_HOST], CONF_WEATHER: entry.options.get(CONF_WEATHER) or (known[0] if len(known) == 1 else None)}
        return self.async_show_form(
            step_id="init", errors=errors,
            data_schema=self.add_suggested_values_to_schema(schema, user_input or {k: v for k, v in now.items() if v}),
            description_placeholders={
                "rooms": "\n".join(f"- {'📡 ' if s.unique_id == MAIN else ''}{s.title}" for s in rooms) or "–",
                "version": radar.firmware if radar else "–",
                "page": f"http://{entry.data[CONF_HOST]}/radar",
            },
        )


class RoomFlow(ConfigSubentryFlow):
    """Nastavení jedné místnosti."""

    _piece = ""

    # ---- přidání --------------------------------------------------------
    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Místnosti se zakládají na stránce radaru, tady se jen hned načtou."""
        entry = self._get_entry()
        if entry.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="not_ready")
        radar = entry.runtime_data
        if user_input is None and (added := await radar.async_read_rooms()):
            return self.async_abort(reason="added", description_placeholders={"rooms": ", ".join(added)})
        free = {r.key: r.name for r in radar.rooms_known.removed()}
        if user_input is not None and (key := user_input["piece"]) in free:
            return self.async_create_entry(title=free[key], data={}, unique_id=key)
        if not free:
            return self.async_abort(reason="nothing_new", description_placeholders={"page": f"http://{radar.host}/radar"})
        return self.async_show_form(step_id="user", data_schema=_choice(free))

    # ---- nastavení ------------------------------------------------------
    def _drawn(self) -> list[Device] | None:
        """Kusy z výkresu místnosti, None = radar není dostupný."""
        entry = self._get_entry()
        if entry.state is not ConfigEntryState.LOADED:
            return None
        return devices(entry.runtime_data.plan_of(self._get_reconfigure_subentry().unique_id))

    def _saved(self, **change: Any) -> SubentryFlowResult:
        sub = self._get_reconfigure_subentry()
        return self.async_update_and_abort(self._get_entry(), sub, data={**sub.data, **change}, reason="saved")

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Rozcestník."""
        return self.async_show_menu(
            step_id="reconfigure", menu_options=["devices", "values", "room", "area"],
            description_placeholders={"name": self._get_reconfigure_subentry().title},
        )

    async def async_step_devices(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Která entita patří ke kusu ve výkresu."""
        sub, drawn = self._get_reconfigure_subentry(), self._drawn()
        if not drawn:
            return self.async_abort(reason="not_ready" if drawn is None else "no_devices")
        links = sub.data.get(CONF_LINKS, {})
        if user_input is not None:
            chosen = {d.key: user_input[d.name] for d in drawn if user_input.get(d.name)}
            show = {k: v for k, v in sub.data.get(CONF_SHOW, {}).items() if k in chosen}
            return self._saved(**{CONF_LINKS: chosen, CONF_SHOW: show})
        fields = {
            vol.Optional(d.name, description={"suggested_value": links.get(d.key)}): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=DOMAINS[d.kind]) if d.kind in DOMAINS else selector.EntitySelectorConfig()
            )
            for d in drawn
        }
        return self.async_show_form(step_id="devices", data_schema=vol.Schema(fields), description_placeholders={"name": sub.title})

    async def async_step_values(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """U kterého kusu nastavit, co ukázat."""
        drawn = self._drawn()
        if drawn is None:
            return self.async_abort(reason="not_ready")
        links = self._get_reconfigure_subentry().data.get(CONF_LINKS, {})
        names = {d.key: d.name for d in drawn if d.key in links}
        if not names:
            return self.async_abort(reason="no_links")
        if user_input is not None:
            self._piece = user_input["piece"]
            return await self.async_step_value()
        return self.async_show_form(step_id="values", data_schema=_choice(names), last_step=False)

    async def async_step_value(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Co ukázat u jednoho kusu. Nic nevybráno = podle druhu entity."""
        sub, piece = self._get_reconfigure_subentry(), self._piece
        show = sub.data.get(CONF_SHOW, {})
        if user_input is not None:
            chosen = {k: v for k, v in user_input.items() if v}
            show = {k: v for k, v in show.items() if k != piece}
            return self._saved(**{CONF_SHOW: {**show, piece: chosen} if chosen else show})
        entity = sub.data.get(CONF_LINKS, {}).get(piece, "")
        kinds = ["state", *SHOWN.get(entity.split(".")[0], []), "none"]
        schema = vol.Schema({
            vol.Optional("what"): selector.SelectSelector(selector.SelectSelectorConfig(options=kinds, multiple=True, mode=selector.SelectSelectorMode.LIST, translation_key="show")),
            vol.Optional("extra"): selector.EntitySelector(selector.EntitySelectorConfig(multiple=True)),
        })
        now = show.get(piece, {})
        now = {**now, "what": [w for w in now.get("what", []) if w in kinds]}
        name = next((d.name for d in self._drawn() or [] if d.key == piece), "")
        return self.async_show_form(step_id="value", data_schema=self.add_suggested_values_to_schema(schema, now), description_placeholders={"name": name})

    async def async_step_room(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Co ukázat nad mapou."""
        sub = self._get_reconfigure_subentry()
        if user_input is not None:
            return self._saved(**{CONF_ROOM: {k: v for k, v in user_input.items() if v}})
        fields: dict[Any, Any] = {
            vol.Optional(kind): selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor", device_class=kind)) for kind in ROOM_VALUES
        }
        fields[vol.Optional(ROOM_CLIMATE)] = selector.EntitySelector(selector.EntitySelectorConfig(domain="climate"))
        fields[vol.Optional(ROOM_OTHER)] = selector.EntitySelector(selector.EntitySelectorConfig(domain=["sensor", "binary_sensor"], multiple=True))
        schema = self.add_suggested_values_to_schema(vol.Schema(fields), sub.data.get(CONF_ROOM, {}))
        return self.async_show_form(step_id="room", data_schema=schema, description_placeholders={"name": sub.title})

    async def async_step_area(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Oblast v Home Assistantu. Platí ta u zařízení, tady se jen pohodlně změní."""
        entry, sub, registry = self._get_entry(), self._get_reconfigure_subentry(), dr.async_get(self.hass)
        device = registry.async_get_device_by_identifier((DOMAIN, card_id(entry.data[CONF_MAC], sub.unique_id)), entry.entry_id)
        if device is None:
            return self.async_abort(reason="not_ready")
        if user_input is not None:
            registry.async_update_device(device.id, area_id=user_input.get(CONF_AREA))
            return self.async_abort(reason="saved")
        schema = vol.Schema({vol.Optional(CONF_AREA): selector.AreaSelector()})
        return self.async_show_form(step_id="area", data_schema=self.add_suggested_values_to_schema(schema, {CONF_AREA: device.area_id} if device.area_id else {}), description_placeholders={"name": sub.title})


def _choice(names: dict[str, str]) -> vol.Schema:
    options = [selector.SelectOptionDict(value=k, label=v) for k, v in names.items()]
    return vol.Schema({vol.Required("piece"): selector.SelectSelector(selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.LIST))})

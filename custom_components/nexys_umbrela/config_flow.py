"""Přidání radaru: ohlásí se sám, najde se prohledáním sítě, nebo se zadá adresa."""

from __future__ import annotations

import asyncio
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import SOURCE_INTEGRATION_DISCOVERY, ConfigEntry, ConfigEntryState, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import discovery_flow, selector
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .const import CONF_AREA, CONF_LINKS, CONF_MAC, CONF_ROOM, CONF_SHOW, DOMAIN, ROOM_CLIMATE, ROOM_OTHER, ROOM_VALUES
from .discovery import Found, async_scan, async_whois, is_umbrela
from .plan import devices

MANUAL = "manual"


class UmbrelaConfigFlow(ConfigFlow, domain=DOMAIN):
    """Průvodce přidáním."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Nastavení přidaného radaru."""
        return UmbrelaOptionsFlow()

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
    """Propojení mapy s Home Assistantem."""

    _piece = ""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Rozcestník."""
        return self.async_show_menu(step_id="init", menu_options=["devices", "values", "room"])

    async def async_step_devices(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Která entita patří ke kusu ve výkresu."""
        entry = self.config_entry
        if entry.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="not_ready")
        drawn = devices(entry.runtime_data.plan)
        if not drawn:
            return self.async_abort(reason="no_devices")
        links = entry.options.get(CONF_LINKS, {})
        if user_input is not None:
            chosen = {d.key: user_input[d.name] for d in drawn if user_input.get(d.name)}
            show = {k: v for k, v in entry.options.get(CONF_SHOW, {}).items() if k in chosen}
            return self.async_create_entry(data={**entry.options, CONF_LINKS: chosen, CONF_SHOW: show})
        fields = {
            vol.Optional(d.name, description={"suggested_value": links.get(d.key)}): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=DOMAINS[d.kind]) if d.kind in DOMAINS else selector.EntitySelectorConfig()
            )
            for d in drawn
        }
        return self.async_show_form(step_id="devices", data_schema=vol.Schema(fields))

    async def async_step_values(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """U kterého kusu nastavit, co ukázat."""
        entry = self.config_entry
        if entry.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="not_ready")
        links = entry.options.get(CONF_LINKS, {})
        names = {d.key: d.name for d in devices(entry.runtime_data.plan) if d.key in links}
        if not names:
            return self.async_abort(reason="no_links")
        if user_input is not None:
            self._piece = user_input["piece"]
            return await self.async_step_value()
        options = [selector.SelectOptionDict(value=k, label=v) for k, v in names.items()]
        schema = vol.Schema({vol.Required("piece"): selector.SelectSelector(selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.LIST))})
        return self.async_show_form(step_id="values", data_schema=schema, last_step=False)

    async def async_step_value(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Co ukázat u jednoho kusu. Nic nevybráno = podle druhu entity."""
        entry, piece = self.config_entry, self._piece
        show = entry.options.get(CONF_SHOW, {})
        if user_input is not None:
            chosen = {k: v for k, v in user_input.items() if v}
            show = {k: v for k, v in show.items() if k != piece}
            return self.async_create_entry(data={**entry.options, CONF_SHOW: {**show, piece: chosen} if chosen else show})
        entity = entry.options.get(CONF_LINKS, {}).get(piece, "")
        kinds = ["state", *SHOWN.get(entity.split(".")[0], []), "none"]
        schema = vol.Schema({
            vol.Optional("what"): selector.SelectSelector(selector.SelectSelectorConfig(options=kinds, multiple=True, mode=selector.SelectSelectorMode.LIST, translation_key="show")),
            vol.Optional("extra"): selector.EntitySelector(selector.EntitySelectorConfig(multiple=True)),
        })
        now = show.get(piece, {})
        now = {**now, "what": [w for w in now.get("what", []) if w in kinds]}
        name = next((d.name for d in devices(entry.runtime_data.plan) if d.key == piece), "") if entry.state is ConfigEntryState.LOADED else ""
        return self.async_show_form(step_id="value", data_schema=self.add_suggested_values_to_schema(schema, now), description_placeholders={"name": name})

    async def async_step_room(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Co ukázat nad mapou."""
        entry = self.config_entry
        if user_input is not None:
            return self.async_create_entry(data={**entry.options, CONF_ROOM: {k: v for k, v in user_input.items() if v}})
        fields: dict[Any, Any] = {
            vol.Optional(kind): selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor", device_class=kind)) for kind in ROOM_VALUES
        }
        fields[vol.Optional(ROOM_CLIMATE)] = selector.EntitySelector(selector.EntitySelectorConfig(domain="climate"))
        fields[vol.Optional(ROOM_OTHER)] = selector.EntitySelector(selector.EntitySelectorConfig(domain=["sensor", "binary_sensor"], multiple=True))
        schema = self.add_suggested_values_to_schema(vol.Schema(fields), entry.options.get(CONF_ROOM, {}))
        return self.async_show_form(step_id="room", data_schema=schema)

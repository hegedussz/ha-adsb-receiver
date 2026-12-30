"""Config flow for the ADS-B Receiver integration."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_SCAN_INTERVAL, CONF_URL, UnitOfLength, UnitOfTime
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)
import voluptuous as vol

from .const import (
    CONF_RADIUS,
    CONF_SHOW_ON_MAP,
    CONF_SOURCE_TYPE,
    DEFAULT_RADIUS,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SHOW_ON_MAP,
    DOMAIN,
)
from .coordinator import AdsbConfigEntry
from .sources import AdsbError, async_detect

URL_SCHEMA = vol.Schema({vol.Required(CONF_URL): str})

OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_RADIUS, default=DEFAULT_RADIUS): NumberSelector(
            NumberSelectorConfig(
                min=1,
                max=500,
                step=1,
                mode=NumberSelectorMode.BOX,
                unit_of_measurement=UnitOfLength.KILOMETERS,
            )
        ),
        vol.Required(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): NumberSelector(
            NumberSelectorConfig(
                min=2,
                max=300,
                step=1,
                mode=NumberSelectorMode.BOX,
                unit_of_measurement=UnitOfTime.SECONDS,
            )
        ),
        vol.Required(CONF_SHOW_ON_MAP, default=DEFAULT_SHOW_ON_MAP): BooleanSelector(),
    }
)


class AdsbConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle setup from the UI."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the address."""
        errors: dict[str, str] = {}
        if user_input is not None:
            session = async_get_clientsession(self.hass)
            try:
                source = await async_detect(session, user_input[CONF_URL])
            except AdsbError:
                errors["base"] = "cannot_connect"
            else:
                data = {CONF_URL: source.url, CONF_SOURCE_TYPE: source.type}
                self._async_abort_entries_match(data)
                if source.unique_id:
                    await self.async_set_unique_id(source.unique_id)
                    self._abort_if_unique_id_configured(updates=data)
                return self.async_create_entry(title=source.title, data=data)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(URL_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address of an existing receiver."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            session = async_get_clientsession(self.hass)
            try:
                source = await async_detect(session, user_input[CONF_URL])
            except AdsbError:
                errors["base"] = "cannot_connect"
            else:
                if (
                    source.type != entry.data[CONF_SOURCE_TYPE]
                    or source.unique_id != entry.unique_id
                ):
                    return self.async_abort(reason="wrong_device")
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_URL: source.url}
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                URL_SCHEMA, user_input or entry.data
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(entry: AdsbConfigEntry) -> AdsbOptionsFlow:
        """Return the options flow."""
        return AdsbOptionsFlow()


class AdsbOptionsFlow(OptionsFlowWithReload):
    """Handle the options."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the options form."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, self.config_entry.options
            ),
        )

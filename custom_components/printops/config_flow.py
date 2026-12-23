"""Config flow for the PrintOps integration."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import callback
from homeassistant.helpers.selector import NumberSelector, NumberSelectorConfig, NumberSelectorMode

from .api import PrintOpsAuthError, PrintOpsClient, PrintOpsConnectionError
from .const import (
    CONF_API_KEY,
    CONF_URL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)


def _host_of(url: str) -> str:
    parsed = urlparse(url if "//" in url else f"https://{url}")
    return (parsed.netloc or parsed.path).lower()


DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_URL): str,
        vol.Required(CONF_API_KEY): str,
    }
)


class PrintOpsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the initial config flow."""

    VERSION = 2

    async def _async_validate(self, url: str, api_key: str) -> str | None:
        """Return an error key, or None when the connection works."""
        from homeassistant.helpers.aiohttp_client import async_get_clientsession

        client = PrintOpsClient(async_get_clientsession(self.hass), url, api_key)
        try:
            await client.async_health()
        except PrintOpsAuthError:
            return "invalid_auth"
        except PrintOpsConnectionError:
            return "cannot_connect"
        except Exception:
            return "unknown"
        return None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            url = user_input[CONF_URL].strip()
            api_key = user_input[CONF_API_KEY].strip()
            if urlparse(url).scheme not in ("http", "https"):
                errors["base"] = "invalid_scheme"
            else:
                host = _host_of(url)
                await self.async_set_unique_id(host)
                self._abort_if_unique_id_configured()
                error = await self._async_validate(url, api_key)
                if error is None:
                    return self.async_create_entry(
                        title=f"PrintOps ({host})",
                        data={CONF_URL: url, CONF_API_KEY: api_key},
                    )
                errors["base"] = error
        return self.async_show_form(step_id="user", data_schema=DATA_SCHEMA, errors=errors)

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """Ask for a new API key when the old one stops working."""
        self._reauth_entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._reauth_entry
        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()
            error = await self._async_validate(entry.data[CONF_URL], api_key)
            if error is None:
                self.hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_API_KEY: api_key})
                await self.hass.config_entries.async_reload(entry.entry_id)
                return self.async_abort(reason="reauth_successful")
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): str}),
            errors=errors,
            description_placeholders={CONF_URL: entry.data[CONF_URL]},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> PrintOpsOptionsFlow:
        return PrintOpsOptionsFlow()


class PrintOpsOptionsFlow(OptionsFlow):
    """Let the user change the poll interval."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_SCAN_INTERVAL, default=current): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_SCAN_INTERVAL,
                            max=MAX_SCAN_INTERVAL,
                            step=5,
                            mode=NumberSelectorMode.SLIDER,
                            unit_of_measurement="s",
                        )
                    )
                }
            ),
        )

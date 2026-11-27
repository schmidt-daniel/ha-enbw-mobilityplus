"""Config flow for EnBW mobility+ vouchers.

Two ways to authenticate, both entirely inside Home Assistant:
  * "browser" — HA shows the Auth0 login URL; you log in (in Chrome with device
    emulation) and paste the emob://... redirect back into HA. HA does the PKCE
    code exchange itself.
  * "token"   — paste a refresh_token you already have (e.g. from get_refresh_token.py).
"""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .auth import (
    EnbwAuthError,
    build_authorize_url,
    exchange_code,
    extract_code,
    new_pkce,
    random_state,
    refresh_access_token,
)
from .const import CONF_REDIRECT_URL, CONF_REFRESH_TOKEN, DOMAIN


class EnbwVoucherConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for EnBW mobility+ vouchers."""

    VERSION = 1

    def __init__(self) -> None:
        self._verifier: str | None = None
        self._state: str | None = None
        self._authorize_url: str | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="user", menu_options=["browser", "token"]
        )

    # --- Option 1: log in via browser, paste the emob:// redirect ---------------

    async def async_step_browser(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if self._verifier is None:
            self._verifier, challenge = new_pkce()
            self._state = random_state()
            self._authorize_url = build_authorize_url(
                challenge, self._state, random_state()
            )

        errors: dict[str, str] = {}
        if user_input is not None:
            session = async_get_clientsession(self.hass)
            try:
                code = extract_code(user_input[CONF_REDIRECT_URL], self._state)
                tok = await exchange_code(session, code, self._verifier)
            except EnbwAuthError:
                errors["base"] = "invalid_auth"
            except Exception:  # noqa: BLE001
                errors["base"] = "cannot_connect"
            else:
                return await self._create(tok["refresh_token"])

        return self.async_show_form(
            step_id="browser",
            data_schema=vol.Schema({vol.Required(CONF_REDIRECT_URL): str}),
            description_placeholders={"authorize_url": self._authorize_url},
            errors=errors,
        )

    # --- Option 2: paste an existing refresh_token ------------------------------

    async def async_step_token(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            token = user_input[CONF_REFRESH_TOKEN].strip()
            session = async_get_clientsession(self.hass)
            try:
                await refresh_access_token(session, token)
            except EnbwAuthError:
                errors["base"] = "invalid_auth"
            except Exception:  # noqa: BLE001
                errors["base"] = "cannot_connect"
            else:
                return await self._create(token)

        return self.async_show_form(
            step_id="token",
            data_schema=vol.Schema({vol.Required(CONF_REFRESH_TOKEN): str}),
            errors=errors,
        )

    # --- reauth reuses the browser flow -----------------------------------------

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> ConfigFlowResult:
        return await self.async_step_browser()

    async def _create(self, refresh_token: str) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        existing = self._async_current_entries()
        if existing:
            self.hass.config_entries.async_update_entry(
                existing[0], data={CONF_REFRESH_TOKEN: refresh_token}
            )
            await self.hass.config_entries.async_reload(existing[0].entry_id)
            return self.async_abort(reason="reauth_successful")
        return self.async_create_entry(
            title="EnBW mobility+ Voucher",
            data={CONF_REFRESH_TOKEN: refresh_token},
        )

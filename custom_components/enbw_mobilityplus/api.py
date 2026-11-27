"""Shared EnBW API client: token handling, charging-account-id, headers, retries."""
from __future__ import annotations

import logging
import uuid

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .auth import EnbwAuthError, refresh_access_token
from .const import (
    APP_API_KEY,
    APP_VERSION,
    CONF_REFRESH_TOKEN,
    PROFILES_URL,
    SUBSCRIPTION_KEY,
    VERSION_CODE,
)

_LOGGER = logging.getLogger(__name__)


class EnbwClient:
    """One authenticated client shared by all coordinators of a config entry."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._session = async_get_clientsession(hass)
        self._access_token: str | None = None
        self._install_id = str(uuid.uuid4())
        self.account_id: str | None = None

    async def _ensure_token(self) -> None:
        try:
            tok = await refresh_access_token(self._session, self.entry.data[CONF_REFRESH_TOKEN])
        except EnbwAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        self._access_token = tok["access_token"]
        new_refresh = tok.get("refresh_token")
        if new_refresh and new_refresh != self.entry.data[CONF_REFRESH_TOKEN]:
            data = {**self.entry.data, CONF_REFRESH_TOKEN: new_refresh}
            self.hass.config_entries.async_update_entry(self.entry, data=data)

    def _headers(self) -> dict:
        headers = {
            "Authorization": f"Bearer {self._access_token}",
            "Ocp-Apim-Subscription-Key": SUBSCRIPTION_KEY,
            "apiKey": APP_API_KEY,
            "Accept": "application/json",
            "Accept-Language": "de",
            "installationIdentifier": self._install_id,
            "platform": "Android",
            "appVersion": APP_VERSION,
            "osVersion": "34",
            "versionCode": VERSION_CODE,
            "deviceModel": "HomeAssistant",
            "User-Agent": "okhttp/4.12.0",
        }
        if self.account_id:
            headers["charging-account-id"] = self.account_id
        return headers

    async def _fetch_account_id(self) -> str | None:
        async with self._session.get(PROFILES_URL, headers=self._headers()) as resp:
            resp.raise_for_status()
            profiles = await resp.json()
        if not isinstance(profiles, list) or not profiles:
            return None
        active = next((p for p in profiles if p.get("active")), None)
        chosen = active or profiles[0]
        acc = chosen.get("chargingAccountId")
        if not acc:
            acc = next(
                (p.get("chargingAccountId") for p in profiles if p.get("chargingAccountId")),
                None,
            )
        return acc

    async def get_json(self, url: str, params: dict | None = None):
        """GET with auth; refreshes token on 401 and account-id on 400, once each."""
        await self._ensure_token()
        if self.account_id is None:
            self.account_id = await self._fetch_account_id()
        try:
            return await self._raw_get(url, params)
        except aiohttp.ClientResponseError as err:
            if err.status == 401:
                await self._ensure_token()
                return await self._raw_get(url, params)
            if err.status == 400:
                # account id may be stale/missing -> refresh and retry once
                self.account_id = await self._fetch_account_id()
                return await self._raw_get(url, params)
            raise

    async def _raw_get(self, url: str, params: dict | None):
        async with self._session.get(
            url, headers=self._headers(), params=params
        ) as resp:
            resp.raise_for_status()
            return await resp.json()

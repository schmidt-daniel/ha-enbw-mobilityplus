"""Shared EnBW API client: token handling, profile/account-id, headers, retries."""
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
    STOP_URL,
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
        self.profile: dict | None = None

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

    async def fetch_profile(self) -> dict | None:
        """Direct profiles call (no account-id needed); caches account id + profile."""
        await self._ensure_token()
        async with self._session.get(PROFILES_URL, headers=self._headers()) as resp:
            resp.raise_for_status()
            profiles = await resp.json()
        chosen = None
        if isinstance(profiles, list) and profiles:
            chosen = next((p for p in profiles if p.get("active")), None) or profiles[0]
            acc = chosen.get("chargingAccountId") or next(
                (p.get("chargingAccountId") for p in profiles if p.get("chargingAccountId")),
                None,
            )
            self.account_id = acc
        self.profile = chosen
        return chosen

    async def get_json(self, url: str, params: dict | None = None):
        """GET with auth; refreshes token on 401 and profile/account on 400, once each."""
        await self._ensure_token()
        if self.account_id is None:
            await self.fetch_profile()
        try:
            return await self._raw_get(url, params)
        except aiohttp.ClientResponseError as err:
            if err.status == 401:
                await self._ensure_token()
                return await self._raw_get(url, params)
            if err.status == 400:
                await self.fetch_profile()
                return await self._raw_get(url, params)
            raise

    async def get_json_safe(self, url: str, default, params: dict | None = None):
        """Like get_json but returns `default` on error (for non-critical endpoints)."""
        try:
            return await self.get_json(url, params)
        except ConfigEntryAuthFailed:
            raise
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("EnBW request to %s failed: %s", url, err)
            return default

    async def _raw_get(self, url: str, params: dict | None):
        async with self._session.get(
            url, headers=self._headers(), params=params
        ) as resp:
            resp.raise_for_status()
            return await resp.json()

    async def stop_charging(self, transaction_id: str) -> None:
        """Remote-stop the running charging session (POST v1/chargings/stop).

        Raises aiohttp.ClientResponseError on an API error and
        ConfigEntryAuthFailed if the token cannot be refreshed.
        """
        await self._ensure_token()
        if self.account_id is None:
            await self.fetch_profile()
        payload = {"transactionId": transaction_id}
        try:
            await self._raw_post(STOP_URL, payload)
        except aiohttp.ClientResponseError as err:
            if err.status == 401:
                await self._ensure_token()
                await self._raw_post(STOP_URL, payload)
            else:
                raise

    async def _raw_post(self, url: str, payload: dict) -> None:
        # The stop endpoint returns an empty body (204/Void), so we don't parse it.
        async with self._session.post(
            url, headers=self._headers(), json=payload
        ) as resp:
            resp.raise_for_status()

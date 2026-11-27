"""Token handling + data fetching for EnBW mobility+ vouchers."""
from __future__ import annotations

import logging
import uuid
from datetime import timedelta

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .auth import EnbwAuthError, refresh_access_token
from .const import (
    APP_API_KEY,
    APP_VERSION,
    CONF_REFRESH_TOKEN,
    PROFILES_URL,
    SUBSCRIPTION_KEY,
    UPDATE_INTERVAL_MINUTES,
    VERSION_CODE,
    WALLET_URL,
)

_LOGGER = logging.getLogger(__name__)


class EnbwVoucherCoordinator(DataUpdateCoordinator):
    """Keeps the access token fresh and polls the voucher wallet."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name="EnBW mobility+ voucher",
            update_interval=timedelta(minutes=UPDATE_INTERVAL_MINUTES),
        )
        self.entry = entry
        self._session = async_get_clientsession(hass)
        self._access_token: str | None = None
        self._install_id = str(uuid.uuid4())
        self._account_id: str | None = None

    @property
    def _refresh_token(self) -> str:
        return self.entry.data[CONF_REFRESH_TOKEN]

    async def _ensure_token(self) -> None:
        tok = await refresh_access_token(self._session, self._refresh_token)
        self._access_token = tok["access_token"]
        new_refresh = tok.get("refresh_token")
        if new_refresh and new_refresh != self._refresh_token:
            # Persist rotated refresh token so we don't get locked out.
            data = {**self.entry.data, CONF_REFRESH_TOKEN: new_refresh}
            self.hass.config_entries.async_update_entry(self.entry, data=data)

    def _headers(self) -> dict:
        """Base headers the app sends on every call (mirrors the yn0 interceptor)."""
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
        if self._account_id:
            headers["charging-account-id"] = self._account_id
        return headers

    async def _fetch_account_id(self) -> str | None:
        """The wallet is account-scoped: get the active profile's chargingAccountId."""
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

    async def _get_wallet(self) -> dict:
        async with self._session.get(WALLET_URL, headers=self._headers()) as resp:
            if resp.status == 401:
                await self._ensure_token()
                async with self._session.get(WALLET_URL, headers=self._headers()) as r2:
                    r2.raise_for_status()
                    return await r2.json()
            resp.raise_for_status()
            return await resp.json()

    async def _async_update_data(self) -> dict:
        try:
            await self._ensure_token()
            if self._account_id is None:
                self._account_id = await self._fetch_account_id()
            try:
                wallet = await self._get_wallet()
            except aiohttp.ClientResponseError as err:
                # Account id may be stale/missing -> refresh it once and retry.
                if err.status == 400:
                    self._account_id = await self._fetch_account_id()
                    wallet = await self._get_wallet()
                else:
                    raise
        except EnbwAuthError as err:
            from homeassistant.exceptions import ConfigEntryAuthFailed

            raise ConfigEntryAuthFailed(str(err)) from err
        except aiohttp.ClientError as err:
            raise UpdateFailed(f"Error talking to EnBW API: {err}") from err

        credits = wallet.get("credits") or []
        discounts = wallet.get("discounts") or []
        total_remaining = sum(float(c.get("remainingAmount", 0) or 0) for c in credits)
        currency = next(
            (c.get("amountCurrency") for c in credits if c.get("amountCurrency")),
            "EUR",
        )
        return {
            "credits": credits,
            "discounts": discounts,
            "total_remaining": round(total_remaining, 2),
            "currency": currency,
            "charging_account_id": self._account_id,
        }

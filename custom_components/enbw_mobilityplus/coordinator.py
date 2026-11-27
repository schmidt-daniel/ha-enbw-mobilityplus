"""Coordinators: account (vouchers/profile/cards/invoices, slow) and charging (adaptive)."""
from __future__ import annotations

import logging
from datetime import timedelta

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import EnbwClient
from .const import (
    ACTIVE_URL,
    BOOKINGS_URL,
    CARDS_URL,
    CHARGING_ACTIVE_SECONDS,
    CHARGING_IDLE_SECONDS,
    HISTORY_LIMIT,
    HISTORY_URL,
    INVOICES_URL,
    WALLET_UPDATE_MINUTES,
    WALLET_URL,
)

_LOGGER = logging.getLogger(__name__)


class EnbwAccountCoordinator(DataUpdateCoordinator):
    """Slow poll: profile, voucher wallet, charging cards, invoices, bookings."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: EnbwClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name="EnBW mobility+ account",
            update_interval=timedelta(minutes=WALLET_UPDATE_MINUTES),
        )
        self.client = client

    async def _async_update_data(self) -> dict:
        # Profile is the critical call: validates auth and provides the account id.
        try:
            profile = await self.client.fetch_profile()
        except aiohttp.ClientError as err:
            raise UpdateFailed(f"Error talking to EnBW API: {err}") from err

        # Non-critical: a flaky endpoint must not take the other sensors down.
        wallet = await self.client.get_json_safe(WALLET_URL, {})
        cards = await self.client.get_json_safe(CARDS_URL, [])
        invoices = await self.client.get_json_safe(INVOICES_URL, [])
        bookings = await self.client.get_json_safe(BOOKINGS_URL, [])

        credits = (wallet or {}).get("credits") or []
        discounts = (wallet or {}).get("discounts") or []
        total_remaining = sum(float(c.get("remainingAmount", 0) or 0) for c in credits)
        currency = next(
            (c.get("amountCurrency") for c in credits if c.get("amountCurrency")),
            "EUR",
        )
        return {
            "profile": profile or {},
            "credits": credits,
            "discounts": discounts,
            "total_remaining": round(total_remaining, 2),
            "currency": currency,
            "cards": cards or [],
            "invoices": invoices or [],
            "bookings": bookings or [],
        }


class EnbwChargingCoordinator(DataUpdateCoordinator):
    """Polls the charging monitor (active session) + recent history, adaptively."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: EnbwClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name="EnBW mobility+ charging",
            update_interval=timedelta(seconds=CHARGING_IDLE_SECONDS),
        )
        self.client = client

    async def _async_update_data(self) -> dict:
        try:
            active = await self.client.get_json(ACTIVE_URL)
            history = await self.client.get_json(
                HISTORY_URL, params={"offset": 0, "limit": HISTORY_LIMIT}
            )
        except aiohttp.ClientError as err:
            raise UpdateFailed(f"Error talking to EnBW API: {err}") from err

        sessions = (active or {}).get("activeChargingSessions") or []
        entries = (history or {}).get("chargingHistoryEntries") or []
        self.update_interval = timedelta(
            seconds=CHARGING_ACTIVE_SECONDS if sessions else CHARGING_IDLE_SECONDS
        )
        return {
            "active": sessions,
            "active_count": len(sessions),
            "history": entries,
            "month_cost": (history or {}).get("totalCostsCurrentMonthInEur"),
        }

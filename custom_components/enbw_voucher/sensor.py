"""Sensors for EnBW mobility+ vouchers."""
from __future__ import annotations

from datetime import datetime, timezone

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import EnbwVoucherCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: EnbwVoucherCoordinator = hass.data[DOMAIN][entry.entry_id]

    entities: list[SensorEntity] = [EnbwTotalBalanceSensor(coordinator, entry)]
    for credit in coordinator.data.get("credits", []):
        entities.append(EnbwCreditSensor(coordinator, entry, credit["id"]))
    async_add_entities(entities)


class _BaseEntity(CoordinatorEntity[EnbwVoucherCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: EnbwVoucherCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": "EnBW mobility+",
            "manufacturer": "EnBW",
        }


class EnbwTotalBalanceSensor(_BaseEntity):
    """Sum of remaining balance across all vouchers."""

    _attr_icon = "mdi:wallet-giftcard"
    _attr_state_class = SensorStateClass.TOTAL
    _attr_translation_key = "total_balance"

    def __init__(self, coordinator: EnbwVoucherCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_total_balance"

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data.get("total_remaining")

    @property
    def native_unit_of_measurement(self) -> str | None:
        return self.coordinator.data.get("currency", "EUR")

    @property
    def extra_state_attributes(self) -> dict:
        credits = self.coordinator.data.get("credits", [])
        return {
            "voucher_count": len(credits),
            "discount_count": len(self.coordinator.data.get("discounts", [])),
        }


class EnbwCreditSensor(_BaseEntity):
    """Remaining balance of a single voucher / credit."""

    _attr_icon = "mdi:ticket-percent"
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(
        self, coordinator: EnbwVoucherCoordinator, entry: ConfigEntry, credit_id: str
    ) -> None:
        super().__init__(coordinator, entry)
        self._credit_id = credit_id
        self._attr_unique_id = f"{entry.entry_id}_credit_{credit_id}"

    def _credit(self) -> dict | None:
        for c in self.coordinator.data.get("credits", []):
            if c.get("id") == self._credit_id:
                return c
        return None

    @property
    def available(self) -> bool:
        return super().available and self._credit() is not None

    @property
    def name(self) -> str | None:
        c = self._credit() or {}
        return c.get("headline") or c.get("description") or f"Voucher {self._credit_id[:8]}"

    @property
    def native_value(self) -> float | None:
        c = self._credit()
        if not c:
            return None
        return round(float(c.get("remainingAmount", 0) or 0), 2)

    @property
    def native_unit_of_measurement(self) -> str | None:
        c = self._credit() or {}
        return c.get("amountCurrency", "EUR")

    @property
    def extra_state_attributes(self) -> dict:
        c = self._credit() or {}

        def _ts(epoch) -> str | None:
            if not epoch:
                return None
            # API returns epoch seconds (or ms); normalise.
            val = int(epoch)
            if val > 10_000_000_000:
                val //= 1000
            return datetime.fromtimestamp(val, tz=timezone.utc).isoformat()

        return {
            "original_amount": c.get("amount"),
            "remaining_amount": c.get("remainingAmount"),
            "currency": c.get("amountCurrency"),
            "code": c.get("code"),
            "description": c.get("description"),
            "redeemed_at": _ts(c.get("redeemedAt")),
            "valid_until": _ts(c.get("validUntil")),
        }

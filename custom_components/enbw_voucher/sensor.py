"""Sensors: voucher balances + charging monitor + history."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN


def _parse_dt(value) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        secs = value / 1000 if value > 10_000_000_000 else value
        return datetime.fromtimestamp(secs, tz=timezone.utc)
    parsed = dt_util.parse_datetime(str(value))
    if parsed and parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _active(data: dict | None) -> dict | None:
    sessions = (data or {}).get("active") or []
    return sessions[0] if sessions else None


def _last(data: dict | None) -> dict | None:
    hist = (data or {}).get("history") or []
    return hist[0] if hist else None


# ---------------------------------------------------------------- charging sensors


@dataclass(frozen=True, kw_only=True)
class EnbwSensorDescription(SensorEntityDescription):
    value_fn: Callable[[dict], StateType]


CHARGING_SENSORS: tuple[EnbwSensorDescription, ...] = (
    EnbwSensorDescription(
        key="charging_power",
        translation_key="charging_power",
        icon="mdi:ev-station",
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: (_active(d) or {}).get("lastChargingPowerInKw"),
    ),
    EnbwSensorDescription(
        key="charging_energy",
        translation_key="charging_energy",
        icon="mdi:lightning-bolt",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: (_active(d) or {}).get("energyInKwh"),
    ),
    EnbwSensorDescription(
        key="charging_cost",
        translation_key="charging_cost",
        icon="mdi:cash",
        native_unit_of_measurement="EUR",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda d: (_active(d) or {}).get("totalCostInEur"),
    ),
    EnbwSensorDescription(
        key="charging_duration",
        translation_key="charging_duration",
        icon="mdi:timer-outline",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: (
            round((_active(d) or {}).get("durationInSeconds", 0) / 60)
            if _active(d) and (_active(d) or {}).get("durationInSeconds") is not None
            else None
        ),
    ),
    EnbwSensorDescription(
        key="charging_soc",
        translation_key="charging_soc",
        icon="mdi:battery-charging",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: (_active(d) or {}).get("batteryStateOfChargeInPercent"),
    ),
    # --- history / standalone ---
    EnbwSensorDescription(
        key="last_session_energy",
        translation_key="last_session_energy",
        icon="mdi:history",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: (_last(d) or {}).get("energyInKwh"),
    ),
    EnbwSensorDescription(
        key="last_session_cost",
        translation_key="last_session_cost",
        icon="mdi:cash-clock",
        native_unit_of_measurement="EUR",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda d: (_last(d) or {}).get("totalCostsInEur"),
    ),
    EnbwSensorDescription(
        key="last_session_end",
        translation_key="last_session_end",
        icon="mdi:clock-end",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda d: _parse_dt((_last(d) or {}).get("stoppedAt")),
    ),
    EnbwSensorDescription(
        key="month_cost",
        translation_key="month_cost",
        icon="mdi:calendar-month",
        native_unit_of_measurement="EUR",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda d: (d or {}).get("month_cost"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    data = hass.data[DOMAIN][entry.entry_id]
    wallet = data["wallet"]
    charging = data["charging"]

    entities: list[SensorEntity] = [EnbwTotalBalanceSensor(wallet, entry)]
    for credit in wallet.data.get("credits", []):
        entities.append(EnbwCreditSensor(wallet, entry, credit["id"]))

    for desc in CHARGING_SENSORS:
        entities.append(EnbwChargingSensor(charging, entry, desc))

    async_add_entities(entities)


# ------------------------------------------------------------------- base + vouchers


class _BaseEntity(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": "EnBW mobility+",
            "manufacturer": "EnBW",
        }


class EnbwTotalBalanceSensor(_BaseEntity):
    _attr_icon = "mdi:wallet-giftcard"
    _attr_state_class = SensorStateClass.TOTAL
    _attr_translation_key = "total_balance"

    def __init__(self, coordinator, entry: ConfigEntry) -> None:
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
    _attr_icon = "mdi:ticket-percent"
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(self, coordinator, entry: ConfigEntry, credit_id: str) -> None:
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
        return round(float(c.get("remainingAmount", 0) or 0), 2) if c else None

    @property
    def native_unit_of_measurement(self) -> str | None:
        return (self._credit() or {}).get("amountCurrency", "EUR")

    @property
    def extra_state_attributes(self) -> dict:
        c = self._credit() or {}
        return {
            "original_amount": c.get("amount"),
            "remaining_amount": c.get("remainingAmount"),
            "currency": c.get("amountCurrency"),
            "code": c.get("code"),
            "description": c.get("description"),
            "valid_until": _parse_dt(c.get("validUntil")),
        }


# ------------------------------------------------------------------- charging sensor


class EnbwChargingSensor(_BaseEntity):
    entity_description: EnbwSensorDescription

    def __init__(self, coordinator, entry: ConfigEntry, desc: EnbwSensorDescription) -> None:
        super().__init__(coordinator, entry)
        self.entity_description = desc
        self._attr_unique_id = f"{entry.entry_id}_{desc.key}"

    @property
    def native_value(self) -> StateType | datetime:
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict | None:
        # Expose full session context on the active-session sensors.
        if self.entity_description.key == "charging_power":
            s = _active(self.coordinator.data)
            if s:
                return {
                    "address": s.get("address"),
                    "operator": s.get("operator"),
                    "evse_id": s.get("evseId"),
                    "charge_point_type": s.get("chargePointType"),
                    "transaction_id": s.get("transactionId"),
                    "blocking_fee_in_seconds": s.get("durationUntilBlockingFeeStartInSeconds"),
                }
        if self.entity_description.key == "last_session_energy":
            s = _last(self.coordinator.data)
            if s:
                return {
                    "address": s.get("address"),
                    "operator": s.get("operator"),
                    "started_at": _parse_dt(s.get("startedAt")),
                    "price_per_kwh_cent": s.get("chargingPricePerKwhInCent"),
                }
        return None

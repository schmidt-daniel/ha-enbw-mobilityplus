"""Binary sensor: is an EnBW charging session currently running?"""
from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    charging = hass.data[DOMAIN][entry.entry_id]["charging"]
    async_add_entities([EnbwChargingActiveSensor(charging, entry)])


class EnbwChargingActiveSensor(CoordinatorEntity, BinarySensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "charging_active"
    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING
    _attr_icon = "mdi:ev-station"

    def __init__(self, coordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_charging_active"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": "EnBW mobility+",
            "manufacturer": "EnBW",
        }

    @property
    def is_on(self) -> bool:
        return ((self.coordinator.data or {}).get("active_count") or 0) > 0

    @property
    def extra_state_attributes(self) -> dict:
        sessions = (self.coordinator.data or {}).get("active") or []
        return {"active_session_count": len(sessions)}

"""Button: remote-stop the active charging session."""
from __future__ import annotations

import logging

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    data = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [EnbwStopChargingButton(data["charging"], data["client"], entry)]
    )


class EnbwStopChargingButton(CoordinatorEntity, ButtonEntity):
    """Stops the currently running charging session on press."""

    _attr_has_entity_name = True
    _attr_translation_key = "stop_charging"
    _attr_icon = "mdi:stop-circle-outline"

    def __init__(self, coordinator, client, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._client = client
        self._attr_unique_id = f"{entry.entry_id}_stop_charging"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": "EnBW mobility+",
            "manufacturer": "EnBW",
        }

    @property
    def available(self) -> bool:
        # Only pressable while a session is actually running.
        return super().available and bool((self.coordinator.data or {}).get("active"))

    def _active_transaction_id(self) -> str | None:
        for session in (self.coordinator.data or {}).get("active") or []:
            tid = session.get("transactionId")
            if tid:
                return tid
        return None

    async def async_press(self) -> None:
        transaction_id = self._active_transaction_id()
        if not transaction_id:
            raise HomeAssistantError("Kein aktiver Ladevorgang zum Beenden gefunden.")
        try:
            await self._client.stop_charging(transaction_id)
        except HomeAssistantError:
            raise
        except Exception as err:  # noqa: BLE001
            raise HomeAssistantError(
                f"Ladevorgang konnte nicht beendet werden: {err}"
            ) from err
        # Reflect the stopped session promptly.
        await self.coordinator.async_request_refresh()

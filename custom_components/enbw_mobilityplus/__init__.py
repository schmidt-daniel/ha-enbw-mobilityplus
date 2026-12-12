"""EnBW mobility+ integration (vouchers, account, charging monitor)."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .api import EnbwClient
from .const import DOMAIN
from .coordinator import EnbwAccountCoordinator, EnbwChargingCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up EnBW from a config entry."""
    client = EnbwClient(hass, entry)
    account = EnbwAccountCoordinator(hass, entry, client)
    charging = EnbwChargingCoordinator(hass, entry, client)

    # Account first — validates auth and fetches the profile / charging-account-id.
    await account.async_config_entry_first_refresh()
    await charging.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {
        "client": client,
        "account": account,
        "charging": charging,
    }
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
    return unload_ok

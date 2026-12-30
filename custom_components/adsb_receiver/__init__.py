"""The ADS-B Receiver integration."""

from __future__ import annotations

from homeassistant.const import CONF_URL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import CONF_SOURCE_TYPE
from .coordinator import (
    AdsbConfigEntry,
    AdsbRuntimeData,
    AircraftCoordinator,
    StatusCoordinator,
)
from .sources import SOURCES

PLATFORMS = [Platform.BINARY_SENSOR, Platform.GEO_LOCATION, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: AdsbConfigEntry) -> bool:
    """Set up a receiver."""
    source = SOURCES[entry.data[CONF_SOURCE_TYPE]](
        async_get_clientsession(hass), entry.data[CONF_URL]
    )
    aircraft = AircraftCoordinator(hass, entry, source)
    status = StatusCoordinator(hass, entry, source)
    # Status first: it provides the location for some receivers.
    await status.async_config_entry_first_refresh()
    await aircraft.async_config_entry_first_refresh()

    entry.runtime_data = AdsbRuntimeData(aircraft, status)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AdsbConfigEntry) -> bool:
    """Unload a receiver."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

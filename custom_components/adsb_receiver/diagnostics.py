"""Diagnostics for the ADS-B Receiver integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_URL
from homeassistant.core import HomeAssistant

from .coordinator import AdsbConfigEntry

# Aircraft positions with distance and bearing would reveal the location too.
TO_REDACT = {CONF_URL, "lat", "lon", "receiver_lat", "receiver_lon", "stations"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: AdsbConfigEntry
) -> dict[str, Any]:
    """Return diagnostics without anything that reveals the location."""
    data = entry.runtime_data
    sky = data.aircraft.data
    return {
        "data": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "status": async_redact_data(data.status.data.raw, TO_REDACT),
        "aircraft": {
            "total": len(sky.aircraft),
            "positioned": len(sky.positioned),
            "nearby": len(sky.nearby),
        },
    }

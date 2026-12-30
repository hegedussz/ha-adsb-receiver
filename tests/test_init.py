"""End-to-end tests against a fake receiver."""

import json
from unittest.mock import patch

from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER, ConfigEntryState
from homeassistant.const import CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import async_capture_events

from custom_components.adsb_receiver.const import DOMAIN, EVENT_ENTERED, EVENT_LEFT
from custom_components.adsb_receiver.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.adsb_receiver.sources import _candidates


async def add(hass: HomeAssistant, address: str):
    """Run the user flow."""
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {CONF_URL: address}
    )
    await hass.async_block_till_done()
    return result


async def start_reconfigure(hass: HomeAssistant, entry):
    """Open the reconfigure form."""
    return await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
    )


async def refresh(hass: HomeAssistant, entry) -> None:
    """Poll now."""
    await entry.runtime_data.status.async_refresh()
    await entry.runtime_data.aircraft.async_refresh()
    await hass.async_block_till_done()


def state(hass: HomeAssistant, entity_id: str) -> str | None:
    """Return a state or None if the entity does not exist."""
    found = hass.states.get(entity_id)
    return found.state if found else None


async def test_planefinder(hass: HomeAssistant, planefinder) -> None:
    """The Radar provides all entities."""
    result = await add(hass, planefinder.address)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Plane Finder Radar"
    assert result["result"].unique_id == "pfradar-1234"

    sensor = "sensor.plane_finder_radar_"
    assert state(hass, sensor + "aircraft") == "3"
    assert state(hass, sensor + "aircraft_with_position") == "2"
    assert state(hass, sensor + "nearby_aircraft") == "1"
    assert state(hass, sensor + "mlat_aircraft") == "1"
    assert state(hass, sensor + "nearest_aircraft") == "NEAR1"
    assert state(hass, sensor + "nearest_aircraft_distance") == "11.1"
    assert state(hass, sensor + "message_rate") == "500"
    assert float(state(hass, sensor + "temperature")) == 30
    binary = "binary_sensor.plane_finder_radar_"
    assert state(hass, binary + "plane_finder_feed") == "on"
    assert state(hass, binary + "gps_antenna") == "off"
    assert state(hass, binary + "emergency") == "off"
    assert state(hass, "geo_location.near1") == "11.1"

    assert (await add(hass, planefinder.address))["reason"] == "already_configured"


async def test_planefinder_without_radar_hardware(
    hass: HomeAssistant, planefinder
) -> None:
    """The plain client has no hardware sensors."""
    del planefinder.files["/ajax/pfradar/stats"]
    planefinder.files["/ajax/config"] = {"data_format": "1"}
    result = await add(hass, planefinder.address)
    assert result["title"] == "Plane Finder Client"
    assert state(hass, "sensor.plane_finder_client_aircraft") == "3"
    assert state(hass, "sensor.plane_finder_client_temperature") is None


@pytest.mark.parametrize("suffix", ["", "/tar1090/", "/tar1090/data/aircraft.json"])
async def test_readsb(hass: HomeAssistant, readsb, suffix: str) -> None:
    """Readsb is found from the host as well as from the map address."""
    result = await add(hass, f"http://{readsb.address}{suffix}")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_URL] == f"http://{readsb.address}/tar1090/data"

    sensor = "sensor.ads_b_receiver_"
    assert state(hass, sensor + "aircraft") == "3"
    assert state(hass, sensor + "aircraft_with_position") == "2"  # one is stale
    assert state(hass, sensor + "message_rate") == "100"
    assert state(hass, sensor + "temperature") is None
    assert state(hass, "binary_sensor.ads_b_receiver_plane_finder_feed") is None
    nearest = hass.states.get(sensor + "nearest_aircraft")
    assert nearest.state == "NEAR1"
    assert nearest.attributes["on_ground"] is True
    assert nearest.attributes["altitude_ft"] is None
    assert nearest.attributes["registration"] == "D-TEST"
    assert nearest.attributes["mlat"] is True

    assert (await add(hass, readsb.address))["reason"] == "already_configured"


async def test_readsb_only_aircraft_file(hass: HomeAssistant, readsb) -> None:
    """The other files are optional; Home Assistant's location is used then."""
    del readsb.files["/tar1090/data/receiver.json"]
    del readsb.files["/tar1090/data/stats.json"]
    hass.config.latitude, hass.config.longitude = 50.1, 10.0
    await add(hass, readsb.address)
    assert state(hass, "sensor.ads_b_receiver_nearest_aircraft_distance") == "0.0"
    assert state(hass, "sensor.ads_b_receiver_message_rate") is None


async def test_events_emergency_and_outage(hass: HomeAssistant, readsb) -> None:
    """Aircraft enter, signal an emergency, leave, and the receiver fails."""
    entry = (await add(hass, readsb.address))["result"]
    entered = async_capture_events(hass, EVENT_ENTERED)
    left = async_capture_events(hass, EVENT_LEFT)
    file = readsb.files["/tar1090/data/aircraft.json"]
    file["now"] += 1
    file["aircraft"].append(
        {"hex": "dddddd", "flight": "SOS", "squawk": "7700", "lat": 50.2, "lon": 10}
    )
    await refresh(hass, entry)
    assert [e.data["callsign"] for e in entered] == ["SOS"]
    assert state(hass, "geo_location.sos") is not None
    emergency = hass.states.get("binary_sensor.ads_b_receiver_emergency")
    assert emergency.state == "on"
    assert emergency.attributes["aircraft"][0]["emergency"] == "general"

    file["now"] += 1
    file["aircraft"].pop()
    await refresh(hass, entry)
    assert [e.data["callsign"] for e in left] == ["SOS"]
    assert state(hass, "geo_location.sos") is None

    # The web server still runs, but the decoder no longer writes the file.
    with patch("custom_components.adsb_receiver.sources.MAX_FILE_AGE", -1):
        await refresh(hass, entry)
    assert state(hass, "sensor.ads_b_receiver_aircraft") == "unavailable"

    readsb.files.clear()
    await refresh(hass, entry)
    assert state(hass, "geo_location.near1") is None


async def test_options_reconfigure_and_diagnostics(hass: HomeAssistant, readsb) -> None:
    """Options reload the entry; reconfiguring checks the receiver."""
    entry = (await add(hass, readsb.address))["result"]
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        flow["flow_id"], {"radius": 500, "scan_interval": 5, "show_on_map": False}
    )
    await hass.async_block_till_done()
    assert state(hass, "sensor.ads_b_receiver_nearby_aircraft") == "2"
    assert not hass.states.async_entity_ids("geo_location")

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert "50.0" not in json.dumps(diagnostics)
    assert "127.0.0.1" not in json.dumps(diagnostics)

    flow = await start_reconfigure(hass, entry)
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {CONF_URL: readsb.address}
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()

    readsb.files = {"/ajax/config": {"data_format": "1"}}
    flow = await start_reconfigure(hass, entry)
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {CONF_URL: readsb.address}
    )
    assert result["reason"] == "wrong_device"

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.parametrize("address", ["", "ftp://x", "http://", "127.0.0.1:1", "a b"])
async def test_bad_address(hass: HomeAssistant, address: str) -> None:
    """Unusable addresses show an error instead of failing."""
    result = await add(hass, address)
    assert result["errors"] == {"base": "cannot_connect"}


def test_candidates() -> None:
    """Port 8080 is only tried when no port was given."""
    assert any(":8080/" in url for _, url in _candidates("pi"))
    assert not any(":8080/" in url for _, url in _candidates("pi:80"))

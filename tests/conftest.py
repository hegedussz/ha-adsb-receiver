"""A fake receiver served over real HTTP."""

import copy

from aiohttp import web
import pytest

NOW = 1_700_000_000.0

PF_CONFIG = {
    "data_format": "8",
    "is_pf_radar": True,
    "local_names": "pfradar.local, pfradar-1234.local",
}
PF_AIRCRAFT = {
    "user": {"user_lat": "50.0", "user_lon": "10.0", "user_time": NOW},
    "aircraft": {
        "aaaaaa_0": {
            "adshex": "aaaaaa",
            "callsign": "NEAR1",
            "reg": "",
            "type": "A320",
            "altitude": 3000,
            "speed": 200,
            "lat": 50.1,
            "lon": 10.0,
            "pos_update_time": NOW,
            "is_on_ground": False,
            "is_mlat": True,
            "squawk": "1000",
            "emergency": 0,
        },
        "bbbbbb_0": {
            "adshex": "bbbbbb",
            "lat": 52.0,
            "lon": 10.0,
            "pos_update_time": NOW,
        },
        "cccccc_0": {"adshex": "cccccc"},
    },
}
PF_STATS = {
    "executable_start_time": NOW - 3600.2,
    "client_version": "5.7",
    "total_modes_packets_ps": 500,
    "master_server_bytes_out": 1000,
    "feed": {"paused": None, "last_ok_age": 0, "interval": 10, "mlat_connected": True},
}
PF_HARDWARE = {
    "temperature": 30.0,
    "antenna_open": False,
    "antenna_short": False,
    "not_tracking_sats": False,
    "hardware_major": 1,
    "hardware_minor": 0,
}
READSB_AIRCRAFT = {
    "now": NOW,
    "messages": 1,
    "aircraft": [
        {
            "hex": "aaaaaa",
            "type": "mlat",
            "flight": "NEAR1   ",
            "r": "D-TEST",
            "t": "C172",
            "alt_baro": "ground",
            "gs": 5.5,
            "track": 90.0,
            "baro_rate": 0,
            "squawk": "1000",
            "emergency": "none",
            "lat": 50.1,
            "lon": 10.0,
            "seen_pos": 1.0,
            "mlat": ["lat", "lon"],
        },
        {"hex": "~bbbbbb", "alt_baro": 30000, "lat": 52.0, "lon": 10.0, "seen_pos": 2},
        {"hex": "cccccc", "mlat": [], "lat": 50.0, "lon": 10.0, "seen_pos": 90},
    ],
}
READSB_RECEIVER = {"version": "3.14", "lat": 50.0, "lon": 10.0}
READSB_STATS = {
    "last1min": {"start": NOW - 60, "end": NOW, "messages": 6000},
    "total": {"start": NOW - 3600, "end": NOW, "messages": 9},
}


class FakeReceiver:
    """Paths and the JSON they return; a missing path is a 404."""

    def __init__(self) -> None:
        self.files: dict[str, object] = {}
        self.address = ""

    async def handle(self, request: web.Request) -> web.Response:
        """Answer a request."""
        if request.path not in self.files:
            return web.Response(status=404, text="<html>")
        return web.json_response(self.files[request.path])


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None, socket_enabled: None) -> None:
    """Allow this integration and local sockets."""


@pytest.fixture
async def receiver(aiohttp_server) -> FakeReceiver:
    """Return an empty web server."""
    fake = FakeReceiver()
    app = web.Application()
    app.router.add_get("/{path:.*}", fake.handle)
    server = await aiohttp_server(app)
    fake.address = f"127.0.0.1:{server.port}"
    return fake


@pytest.fixture
def planefinder(receiver: FakeReceiver) -> FakeReceiver:
    """Return a Plane Finder Radar."""
    receiver.files = copy.deepcopy(
        {
            "/ajax/config": PF_CONFIG,
            "/ajax/aircraft": PF_AIRCRAFT,
            "/ajax/stats": PF_STATS,
            "/ajax/pfradar/stats": PF_HARDWARE,
        }
    )
    return receiver


@pytest.fixture
def readsb(receiver: FakeReceiver) -> FakeReceiver:
    """Return a readsb receiver with tar1090."""
    receiver.files = copy.deepcopy(
        {
            "/tar1090/data/aircraft.json": READSB_AIRCRAFT,
            "/tar1090/data/receiver.json": READSB_RECEIVER,
            "/tar1090/data/stats.json": READSB_STATS,
        }
    )
    return receiver

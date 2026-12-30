"""Supported receivers.

Every source turns its own JSON format into the same Snapshot and StatusData,
so the rest of the integration does not depend on the receiver software.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime
import time
from typing import Any

import aiohttp
from yarl import URL

TIMEOUT = aiohttp.ClientTimeout(total=10)

# readsb and dump1090 rewrite their file about every second. If its timestamp
# stands still this long, the decoder has stopped behind a live web server.
MAX_FILE_AGE = 60

SQUAWK_EMERGENCIES = {"7500": "unlawful", "7600": "nordo", "7700": "general"}
ADSB_EMERGENCIES = ("general", "lifeguard", "minfuel", "nordo", "unlawful", "downed")


class AdsbError(Exception):
    """The receiver could not be reached or answered unexpectedly."""


class AdsbNotFound(AdsbError):
    """The receiver does not offer this file or endpoint."""


@dataclass(slots=True, frozen=True)
class Aircraft:
    """One received aircraft, in feet, knots and feet per minute."""

    key: str
    icao: str | None = None
    callsign: str | None = None
    registration: str | None = None
    aircraft_type: str | None = None
    route: str | None = None
    squawk: str | None = None
    altitude: float | None = None
    speed: float | None = None
    vertical_rate: float | None = None
    heading: float | None = None
    on_ground: bool | None = None
    mlat: bool = False
    adsb_emergency: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    position_age: float | None = None
    # Filled in by the coordinator, only for a fresh position.
    distance: float | None = None  # km
    bearing: int | None = None

    @property
    def label(self) -> str:
        """Best available human readable identification."""
        return self.callsign or self.registration or self.icao or self.key

    @property
    def emergency(self) -> str | None:
        """Kind of emergency signalled by the squawk or the ADS-B status."""
        return SQUAWK_EMERGENCIES.get(self.squawk or "") or self.adsb_emergency

    def attributes(self) -> dict[str, Any]:
        """Attributes for entities and events."""
        return {
            "icao": self.icao,
            "callsign": self.callsign,
            "registration": self.registration,
            "aircraft_type": self.aircraft_type,
            "route": self.route,
            "squawk": self.squawk,
            "altitude_ft": self.altitude,
            "speed_kt": self.speed,
            "vertical_rate_fpm": self.vertical_rate,
            "heading": self.heading,
            "on_ground": self.on_ground,
            "mlat": self.mlat,
            "distance_km": self.distance,
            "bearing": self.bearing,
        }


@dataclass(slots=True, frozen=True)
class Snapshot:
    """Aircraft list with the receiver's own location, if it knows it."""

    aircraft: list[Aircraft]
    location: tuple[float, float] | None


@dataclass(slots=True, frozen=True)
class StatusData:
    """Receiver status; `values` only has the keys this receiver supports."""

    values: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ReceiverInfo:
    """Static description of the receiver."""

    model: str
    manufacturer: str | None = None
    sw_version: str | None = None
    hw_version: str | None = None


def _text(value: Any) -> str | None:
    return str(value).strip() or None if value is not None else None


def _location(lat: Any, lon: Any) -> tuple[float, float] | None:
    try:
        location = (float(lat), float(lon))
    except (TypeError, ValueError):
        return None
    return None if location == (0.0, 0.0) else location


class Source(ABC):
    """A receiver on the local network."""

    type: str
    title: str

    def __init__(self, session: aiohttp.ClientSession, url: str) -> None:
        self._session = session
        self.url = url
        self.info = ReceiverInfo(self.title)
        # Stable serial-like identifier, if the receiver has one.
        self.unique_id: str | None = None

    async def _get(self, path: str) -> dict[str, Any]:
        url = f"{self.url}/{path}"
        try:
            async with self._session.get(url, timeout=TIMEOUT) as response:
                if response.status == 404:
                    raise AdsbNotFound(f"{url} does not exist")
                response.raise_for_status()
                data = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise AdsbError(f"Error reading {url}: {err!r}") from err
        if not isinstance(data, dict):
            raise AdsbError(f"Unexpected answer from {url}")
        return data

    @property
    def web_url(self) -> str:
        """Address of the receiver's own web page."""
        return self.url

    @abstractmethod
    async def identify(self) -> None:
        """Check that this kind of receiver answers and fill in `unique_id`."""

    @abstractmethod
    async def snapshot(self) -> Snapshot:
        """Return the aircraft currently received."""

    @abstractmethod
    async def status(self) -> StatusData:
        """Return the receiver status and fill in `info`."""


class PlaneFinderSource(Source):
    """Plane Finder Client, including the Plane Finder Radar hardware."""

    type = "planefinder"
    title = "Plane Finder Client"

    async def identify(self) -> None:
        """Read the configuration."""
        config = await self._get("ajax/config")
        if "data_format" not in config and "is_pf_radar" not in config:
            raise AdsbError("Not a Plane Finder Client")
        if config.get("is_pf_radar"):
            self.title = "Plane Finder Radar"
        # local_names is e.g. "pfradar.local, pfradar-1234.local"; the longest
        # name contains the serial suffix.
        names = [n.strip() for n in str(config.get("local_names") or "").split(",")]
        name = max(names, key=len).removesuffix(".local")
        self.unique_id = name if "-" in name else None

    async def snapshot(self) -> Snapshot:
        """Return the aircraft currently received."""
        data = await self._get("ajax/aircraft")
        user = data.get("user") or {}
        # Ages are measured with the receiver's own clock.
        now = user.get("user_time")
        return Snapshot(
            [self._aircraft(key, raw, now) for key, raw in data["aircraft"].items()],
            _location(user.get("user_lat"), user.get("user_lon")),
        )

    @staticmethod
    def _aircraft(key: str, raw: dict[str, Any], now: float | None) -> Aircraft:
        seen = raw.get("pos_update_time")
        emergency = raw.get("emergency") or 0
        return Aircraft(
            key=key,
            icao=_text(raw.get("adshex")),
            callsign=_text(raw.get("callsign")),
            registration=_text(raw.get("reg")),
            aircraft_type=_text(raw.get("type")),
            route=_text(raw.get("route")),
            squawk=_text(raw.get("squawk")),
            altitude=raw.get("altitude"),
            speed=raw.get("speed"),
            vertical_rate=raw.get("vert_rate"),
            heading=raw.get("heading"),
            on_ground=raw.get("is_on_ground"),
            mlat=bool(raw.get("is_mlat")),
            adsb_emergency=(
                ADSB_EMERGENCIES[emergency - 1]
                if 1 <= emergency <= len(ADSB_EMERGENCIES)
                else None
            ),
            latitude=raw.get("lat"),
            longitude=raw.get("lon"),
            position_age=now - seen if now and seen else None,
        )

    async def status(self) -> StatusData:
        """Return feed statistics and, on the Radar, the hardware status."""
        stats = await self._get("ajax/stats")
        try:
            hardware = await self._get("ajax/pfradar/stats")
        except AdsbNotFound:
            hardware = {}

        self.info = ReceiverInfo(
            model="Plane Finder Radar" if hardware else "Plane Finder Client",
            manufacturer="Plane Finder",
            sw_version=stats.get("client_version"),
        )
        if "hardware_major" in hardware:
            self.info.hw_version = (
                f"{hardware['hardware_major']}.{hardware.get('hardware_minor', 0)}"
            )

        values: dict[str, Any] = {
            "message_rate": stats.get("total_modes_packets_ps"),
            "uploaded": stats.get("master_server_bytes_out"),
        }
        if started := stats.get("executable_start_time"):
            values["started"] = datetime.fromtimestamp(int(started), UTC)
        if feed := stats.get("feed"):
            age = feed.get("last_ok_age")
            limit = max(60, 6 * (feed.get("interval") or 0))
            values["feed"] = not feed.get("paused") and age is not None and age <= limit
            values["mlat"] = feed.get("mlat_connected")
        if hardware:
            values["temperature"] = hardware.get("temperature")
            values["gps_antenna"] = bool(
                hardware.get("antenna_open") or hardware.get("antenna_short")
            )
            values["gps_signal"] = hardware.get("not_tracking_sats")
        return StatusData(values, {"stats": stats, "hardware": hardware})


class ReadsbSource(Source):
    """readsb, dump1090 and everything else that writes aircraft.json."""

    type = "readsb"
    title = "ADS-B receiver"

    def __init__(self, session: aiohttp.ClientSession, url: str) -> None:
        super().__init__(session, url)
        self._location: tuple[float, float] | None = None
        self._file_time: float | None = None
        self._file_changed = 0.0

    @property
    def web_url(self) -> str:
        """The map is served one level above the data directory."""
        return self.url.removesuffix("/data")

    async def identify(self) -> None:
        """Check the aircraft file."""
        data = await self._get("aircraft.json")
        if not isinstance(data.get("aircraft"), list) or "now" not in data:
            raise AdsbError("Not an aircraft.json file")

    async def snapshot(self) -> Snapshot:
        """Return the aircraft currently received."""
        data = await self._get("aircraft.json")
        clock = time.monotonic()
        if data["now"] != self._file_time:
            self._file_time, self._file_changed = data["now"], clock
        elif clock - self._file_changed > MAX_FILE_AGE:
            raise AdsbError("aircraft.json is no longer updated; is the decoder running?")
        return Snapshot([self._aircraft(raw) for raw in data["aircraft"]], self._location)

    @staticmethod
    def _aircraft(raw: dict[str, Any]) -> Aircraft:
        # The second name of a field is the one used by old dump1090 versions.
        altitude = raw.get("alt_baro", raw.get("altitude"))
        emergency = raw.get("emergency")
        return Aircraft(
            key=raw["hex"],
            icao=raw["hex"],
            callsign=_text(raw.get("flight")),
            registration=_text(raw.get("r")),
            aircraft_type=_text(raw.get("t")),
            squawk=_text(raw.get("squawk")),
            altitude=raw.get("alt_geom") if altitude in (None, "ground") else altitude,
            speed=raw.get("gs", raw.get("speed")),
            vertical_rate=raw.get(
                "baro_rate", raw.get("geom_rate", raw.get("vert_rate"))
            ),
            heading=raw.get("track"),
            on_ground=altitude == "ground" if altitude is not None else None,
            mlat="lat" in (raw.get("mlat") or ()) or raw.get("type") == "mlat",
            adsb_emergency=emergency if emergency in ADSB_EMERGENCIES else None,
            latitude=raw.get("lat"),
            longitude=raw.get("lon"),
            position_age=raw.get("seen_pos"),
        )

    async def status(self) -> StatusData:
        """Return what receiver.json and stats.json offer; both are optional."""
        receiver, stats = await asyncio.gather(
            self._optional("receiver.json"), self._optional("stats.json")
        )
        self._location = _location(receiver.get("lat"), receiver.get("lon"))
        self.info = ReceiverInfo(
            model="readsb / dump1090", sw_version=_text(receiver.get("version"))
        )
        values: dict[str, Any] = {}
        minute = stats.get("last1min") or {}
        if "messages" in minute:
            seconds = minute.get("end", 0) - minute.get("start", 0)
            values["message_rate"] = (
                round(minute["messages"] / seconds) if seconds > 0 else None
            )
        if started := (stats.get("total") or {}).get("start"):
            values["started"] = datetime.fromtimestamp(int(started), UTC)
        return StatusData(values, {"receiver": receiver, "stats": stats})

    async def _optional(self, path: str) -> dict[str, Any]:
        try:
            return await self._get(path)
        except AdsbNotFound:
            return {}


SOURCES: dict[str, type[Source]] = {
    source.type: source for source in (PlaneFinderSource, ReadsbSource)
}

DATA_PATHS = (
    "/data",
    "/tar1090/data",
    "/skyaware/data",
    "/dump1090-fa/data",
    "/dump1090/data",
)


def _candidates(address: str) -> list[tuple[type[Source], str]]:
    """Return the places to look, most specific first."""
    address = address.strip()
    if " " in address:
        raise ValueError(address)
    if "://" not in address:
        address = f"http://{address}"
    url = URL(address)
    if url.scheme not in ("http", "https") or not url.host:
        raise ValueError(address)
    root = str(url.origin())
    path = url.path.rstrip("/")
    if path.endswith((".json", ".html")):
        path = path.rpartition("/")[0]

    result: list[tuple[type[Source], str]] = []
    if path:
        result += [(ReadsbSource, f"{root}{path}{end}") for end in ("", "/data")]
    result.append((PlaneFinderSource, root))
    result += [(ReadsbSource, root + data) for data in DATA_PATHS]
    if url.explicit_port is None and url.scheme == "http":
        alternative = str(url.origin().with_port(8080))
        result += [(ReadsbSource, alternative + data) for data in DATA_PATHS]
    return result


async def async_detect(session: aiohttp.ClientSession, address: str) -> Source:
    """Find out which receiver answers at an address typed by the user."""
    try:
        sources = [cls(session, url) for cls, url in _candidates(address)]
    except ValueError as err:
        raise AdsbError(f"Invalid address: {address}") from err
    results = await asyncio.gather(
        *(source.identify() for source in sources), return_exceptions=True
    )
    for source, result in zip(sources, results, strict=True):
        if result is None:
            return source
        if not isinstance(result, AdsbError):
            raise result
    raise AdsbError(f"No supported receiver found at {address}")

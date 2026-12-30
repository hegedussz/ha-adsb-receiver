"""Data coordinators for the ADS-B Receiver integration."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import timedelta
import logging
import math

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util.location import distance as distance_m

from .const import (
    CONF_RADIUS,
    DEFAULT_RADIUS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    EVENT_ENTERED,
    EVENT_LEFT,
    MAX_POSITION_AGE,
    STATUS_INTERVAL,
)
from .sources import AdsbError, Aircraft, Snapshot, Source, StatusData

_LOGGER = logging.getLogger(__name__)

# What malformed data from the receiver can cause while it is being parsed.
PARSE_ERRORS = (AttributeError, KeyError, TypeError, ValueError)

type AdsbConfigEntry = ConfigEntry[AdsbRuntimeData]


@dataclass(slots=True)
class AdsbRuntimeData:
    """Objects shared by the platforms."""

    aircraft: AircraftCoordinator
    status: StatusCoordinator


@dataclass(slots=True, frozen=True)
class AircraftData:
    """Snapshot of the sky."""

    aircraft: dict[str, Aircraft]
    positioned: list[Aircraft]  # fresh position, nearest first
    nearby: dict[str, Aircraft]
    emergencies: list[Aircraft]


def _bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> int:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta = math.radians(lon2 - lon1)
    y = math.sin(delta) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(
        delta
    )
    return round(math.degrees(math.atan2(y, x))) % 360


class AircraftCoordinator(DataUpdateCoordinator[AircraftData]):
    """Polls the aircraft list."""

    config_entry: AdsbConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: AdsbConfigEntry, source: Source
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} aircraft",
            update_interval=timedelta(
                seconds=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
        )
        self.source = source
        self.radius: float = entry.options.get(CONF_RADIUS, DEFAULT_RADIUS)

    async def _async_update_data(self) -> AircraftData:
        try:
            data = self._evaluate(await self.source.snapshot())
        except AdsbError as err:
            raise UpdateFailed(str(err)) from err
        except PARSE_ERRORS as err:
            raise UpdateFailed(f"Unexpected aircraft data: {err!r}") from err
        self._fire_events(data)
        return data

    def _evaluate(self, snapshot: Snapshot) -> AircraftData:
        config = self.hass.config
        home = snapshot.location or (config.latitude, config.longitude)
        aircraft = {a.key: self._locate(a, home) for a in snapshot.aircraft}
        positioned = sorted(
            (a for a in aircraft.values() if a.distance is not None),
            key=lambda a: a.distance,
        )
        return AircraftData(
            aircraft=aircraft,
            positioned=positioned,
            nearby={a.key: a for a in positioned if a.distance <= self.radius},
            emergencies=[a for a in aircraft.values() if a.emergency],
        )

    @staticmethod
    def _locate(aircraft: Aircraft, home: tuple[float, float]) -> Aircraft:
        """Add distance and bearing if the position is fresh."""
        lat, lon = aircraft.latitude, aircraft.longitude
        if lat is None or lon is None or (aircraft.position_age or 0) > MAX_POSITION_AGE:
            return aircraft
        if (meters := distance_m(*home, lat, lon)) is None:
            return aircraft
        return replace(
            aircraft,
            distance=round(meters / 1000, 1),
            bearing=_bearing(*home, lat, lon),
        )

    def _fire_events(self, data: AircraftData) -> None:
        """Announce aircraft entering and leaving the configured radius."""
        if self.data is None:  # first update: everything would be "new"
            return
        before = self.data.nearby
        base = {"entry_id": self.config_entry.entry_id}
        for key in data.nearby.keys() - before.keys():
            self.hass.bus.async_fire(EVENT_ENTERED, base | data.nearby[key].attributes())
        for key in before.keys() - data.nearby.keys():
            last = data.aircraft.get(key)
            if last is None or last.distance is None:
                last = before[key]
            self.hass.bus.async_fire(EVENT_LEFT, base | last.attributes())


class StatusCoordinator(DataUpdateCoordinator[StatusData]):
    """Polls the receiver status."""

    config_entry: AdsbConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: AdsbConfigEntry, source: Source
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} status",
            update_interval=STATUS_INTERVAL,
        )
        self.source = source

    async def _async_update_data(self) -> StatusData:
        try:
            status = await self.source.status()
        except AdsbError as err:
            raise UpdateFailed(str(err)) from err
        except PARSE_ERRORS as err:
            raise UpdateFailed(f"Unexpected status data: {err!r}") from err

        # The start time jitters when the receiver corrects its clock.
        started = status.values.get("started")
        previous = self.data.values.get("started") if self.data else None
        if started and previous and abs(started - previous) < timedelta(seconds=30):
            status.values["started"] = previous
        return status

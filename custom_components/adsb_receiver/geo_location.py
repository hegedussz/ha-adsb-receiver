"""Nearby aircraft on the Home Assistant map."""

from __future__ import annotations

from typing import Any

from homeassistant.components.geo_location import GeolocationEvent
from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_SHOW_ON_MAP, DEFAULT_SHOW_ON_MAP, DOMAIN
from .coordinator import AdsbConfigEntry, AircraftCoordinator
from .sources import Aircraft


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AdsbConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Keep one entity per aircraft within the radius."""
    if not entry.options.get(CONF_SHOW_ON_MAP, DEFAULT_SHOW_ON_MAP):
        return
    coordinator = entry.runtime_data.aircraft
    known: dict[str, AircraftLocation] = {}

    @callback
    def update() -> None:
        nearby = coordinator.data.nearby if coordinator.last_update_success else {}
        for key in known.keys() - nearby.keys():
            hass.async_create_task(known.pop(key).async_remove(force_remove=True))
        new = [
            AircraftLocation(coordinator, nearby[key])
            for key in nearby.keys() - known.keys()
        ]
        known.update({entity.aircraft.key: entity for entity in new})
        if new:
            async_add_entities(new)

    update()
    entry.async_on_unload(coordinator.async_add_listener(update))


class AircraftLocation(CoordinatorEntity[AircraftCoordinator], GeolocationEvent):
    """An aircraft; has no unique ID so it never fills the entity registry."""

    _attr_source = DOMAIN
    _attr_icon = "mdi:airplane"
    _attr_unit_of_measurement = UnitOfLength.KILOMETERS

    def __init__(self, coordinator: AircraftCoordinator, aircraft: Aircraft) -> None:
        super().__init__(coordinator)
        self.aircraft = aircraft

    @callback
    def _handle_coordinator_update(self) -> None:
        # Once out of range the entity is about to be removed; keep the last data.
        if aircraft := self.coordinator.data.nearby.get(self.aircraft.key):
            self.aircraft = aircraft
            super()._handle_coordinator_update()

    @property
    def name(self) -> str:
        """Return callsign, registration or ICAO address."""
        return self.aircraft.label

    @property
    def distance(self) -> float | None:
        """Return the distance from the receiver."""
        return self.aircraft.distance

    @property
    def latitude(self) -> float | None:
        """Return the latitude."""
        return self.aircraft.latitude

    @property
    def longitude(self) -> float | None:
        """Return the longitude."""
        return self.aircraft.longitude

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return flight details."""
        return self.aircraft.attributes()

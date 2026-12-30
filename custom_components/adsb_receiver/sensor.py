"""Sensors for the ADS-B Receiver integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    UnitOfInformation,
    UnitOfLength,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AdsbConfigEntry, AircraftData
from .entity import AdsbEntity
from .sources import StatusData

type Value = str | int | float | datetime | None


@dataclass(frozen=True, kw_only=True)
class AdsbSensorDescription[D](SensorEntityDescription):
    """Describes a sensor."""

    value: Callable[[D], Value]
    attributes: Callable[[D], dict[str, Any]] | None = None


AIRCRAFT_SENSORS: tuple[AdsbSensorDescription[AircraftData], ...] = (
    AdsbSensorDescription(
        key="aircraft",
        translation_key="aircraft",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda d: len(d.aircraft),
    ),
    AdsbSensorDescription(
        key="aircraft_positioned",
        translation_key="aircraft_positioned",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda d: len(d.positioned),
    ),
    AdsbSensorDescription(
        key="aircraft_mlat",
        translation_key="aircraft_mlat",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda d: sum(a.mlat for a in d.aircraft.values()),
    ),
    AdsbSensorDescription(
        key="aircraft_nearby",
        translation_key="aircraft_nearby",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda d: len(d.nearby),
    ),
    AdsbSensorDescription(
        key="nearest_aircraft",
        translation_key="nearest_aircraft",
        value=lambda d: d.positioned[0].label if d.positioned else None,
        attributes=lambda d: d.positioned[0].attributes() if d.positioned else {},
    ),
    AdsbSensorDescription(
        key="nearest_distance",
        translation_key="nearest_distance",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value=lambda d: d.positioned[0].distance if d.positioned else None,
    ),
    AdsbSensorDescription(
        key="farthest_distance",
        translation_key="farthest_distance",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value=lambda d: d.positioned[-1].distance if d.positioned else None,
    ),
)

STATUS_SENSORS: tuple[AdsbSensorDescription[StatusData], ...] = (
    AdsbSensorDescription(
        key="message_rate",
        translation_key="message_rate",
        native_unit_of_measurement="msg/s",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda d: d.values.get("message_rate"),
    ),
    AdsbSensorDescription(
        key="started",
        translation_key="started",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda d: d.values.get("started"),
    ),
    AdsbSensorDescription(
        key="uploaded",
        translation_key="uploaded",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        suggested_unit_of_measurement=UnitOfInformation.MEGABYTES,
        suggested_display_precision=1,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value=lambda d: d.values.get("uploaded"),
    ),
    AdsbSensorDescription(
        key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda d: d.values.get("temperature"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AdsbConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    data = entry.runtime_data
    async_add_entities(
        [AdsbSensor(entry, data.aircraft, d) for d in AIRCRAFT_SENSORS]
        + [
            AdsbSensor(entry, data.status, d)
            for d in STATUS_SENSORS
            if d.key in data.status.data.values
        ]
    )


class AdsbSensor(AdsbEntity, SensorEntity):
    """A receiver sensor."""

    entity_description: AdsbSensorDescription

    @property
    def native_value(self) -> Value:
        """Return the value."""
        return self.entity_description.value(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return details, if the sensor has any."""
        if self.entity_description.attributes is None:
            return None
        return self.entity_description.attributes(self.coordinator.data)

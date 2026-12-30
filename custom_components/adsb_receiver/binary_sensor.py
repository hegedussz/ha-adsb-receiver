"""Binary sensors for the ADS-B Receiver integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AdsbConfigEntry, AircraftData
from .entity import AdsbEntity
from .sources import StatusData


@dataclass(frozen=True, kw_only=True)
class AdsbBinarySensorDescription[D](BinarySensorEntityDescription):
    """Describes a binary sensor."""

    value: Callable[[D], bool | None]
    attributes: Callable[[D], dict[str, Any]] | None = None


EMERGENCY = AdsbBinarySensorDescription[AircraftData](
    key="emergency",
    translation_key="emergency",
    device_class=BinarySensorDeviceClass.SAFETY,
    value=lambda d: bool(d.emergencies),
    attributes=lambda d: {
        "aircraft": [a.attributes() | {"emergency": a.emergency} for a in d.emergencies]
    },
)

STATUS_SENSORS: tuple[AdsbBinarySensorDescription[StatusData], ...] = (
    AdsbBinarySensorDescription(
        key="feed",
        translation_key="feed",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda d: d.values.get("feed"),
    ),
    AdsbBinarySensorDescription(
        key="mlat",
        translation_key="mlat",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda d: d.values.get("mlat"),
    ),
    AdsbBinarySensorDescription(
        key="gps_antenna",
        translation_key="gps_antenna",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda d: d.values.get("gps_antenna"),
    ),
    AdsbBinarySensorDescription(
        key="gps_signal",
        translation_key="gps_signal",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda d: d.values.get("gps_signal"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AdsbConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    data = entry.runtime_data
    async_add_entities(
        [AdsbBinarySensor(entry, data.aircraft, EMERGENCY)]
        + [
            AdsbBinarySensor(entry, data.status, d)
            for d in STATUS_SENSORS
            if d.key in data.status.data.values
        ]
    )


class AdsbBinarySensor(AdsbEntity, BinarySensorEntity):
    """A receiver binary sensor."""

    entity_description: AdsbBinarySensorDescription

    @property
    def is_on(self) -> bool | None:
        """Return the state."""
        return self.entity_description.value(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return details, if the sensor has any."""
        if self.entity_description.attributes is None:
            return None
        return self.entity_description.attributes(self.coordinator.data)

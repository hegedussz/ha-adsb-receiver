"""Base entity for the ADS-B Receiver integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import AdsbConfigEntry, AircraftCoordinator, StatusCoordinator


class AdsbEntity[C: AircraftCoordinator | StatusCoordinator](CoordinatorEntity[C]):
    """Entity that belongs to the receiver."""

    _attr_has_entity_name = True

    def __init__(
        self, entry: AdsbConfigEntry, coordinator: C, description: EntityDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        identifier = entry.unique_id or entry.entry_id
        self._attr_unique_id = f"{identifier}_{description.key}"

        source = coordinator.source
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, identifier)},
            name=entry.title,
            manufacturer=source.info.manufacturer,
            model=source.info.model,
            sw_version=source.info.sw_version,
            hw_version=source.info.hw_version,
            configuration_url=source.web_url,
        )

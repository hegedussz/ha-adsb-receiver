"""Constants for the ADS-B Receiver integration."""

from datetime import timedelta

DOMAIN = "adsb_receiver"

CONF_SOURCE_TYPE = "source_type"

CONF_RADIUS = "radius"
CONF_SHOW_ON_MAP = "show_on_map"

DEFAULT_SCAN_INTERVAL = 10
DEFAULT_RADIUS = 50
DEFAULT_SHOW_ON_MAP = True

STATUS_INTERVAL = timedelta(seconds=30)

# Positions older than this are not used for distances or the map.
MAX_POSITION_AGE = 60

EVENT_ENTERED = f"{DOMAIN}_aircraft_entered"
EVENT_LEFT = f"{DOMAIN}_aircraft_left"

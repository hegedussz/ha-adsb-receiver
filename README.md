# ADS-B Receiver for Home Assistant

[Magyar leírás](README.hu.md)

Shows what your own ADS-B receiver sees in Home Assistant: aircraft counts, the
nearest aircraft, nearby aircraft on the map, and events for automations. It
only reads from the receiver over your local network. No cloud, no account.

## Supported receivers

The type is detected automatically from the address.

| Receiver | Status |
|---|---|
| Plane Finder Radar | tested on real hardware |
| Plane Finder Client without Radar hardware | tested with simulated data |
| readsb, tar1090, dump1090-fa, PiAware/SkyAware, ADSBexchange image and others that serve `aircraft.json` over HTTP | written from the format documentation, tested with simulated data |

Reports from real receivers are welcome in the issues.

## Installation

Needs Home Assistant 2025.8 or newer.

**HACS:** open HACS → ⋮ → *Custom repositories*, add
`https://github.com/hegedussz/ha-adsb-receiver` as an *Integration*, download
**ADS-B Receiver** and restart Home Assistant.

**Manually:** copy `custom_components/adsb_receiver` into the
`custom_components` folder of your configuration and restart.

Then add **ADS-B Receiver** under *Settings → Devices & services* and enter the
address of the receiver, for example `192.168.1.50` or
`http://192.168.1.50/tar1090`.

The nearby radius (50 km by default), the update interval (10 s) and the map can
be changed in the integration's options.

## Entities

| Entity | Receivers |
|---|---|
| Aircraft, with position, MLAT, nearby (counts) | all |
| Nearest aircraft, with type, registration, altitude, speed… as attributes | all |
| Nearest and farthest aircraft distance | all |
| Emergency: squawk 7500/7600/7700 or an ADS-B emergency status, which includes medical flights and minimum fuel | all |
| Message rate, last start | Plane Finder; others if they provide `stats.json` |
| Plane Finder feed, MLAT connection, data uploaded (disabled by default) | Plane Finder |
| Temperature, GPS antenna, GPS reception | Plane Finder Radar |

Distances are measured from the receiver's location, or from your Home Assistant
location if the receiver does not publish one.

## Map

Nearby aircraft are temporary `geo_location` entities:

```yaml
type: map
geo_location_sources:
  - adsb_receiver
entities:
  - zone.home
```

To keep them out of the database (this excludes every `geo_location` source):

```yaml
recorder:
  exclude:
    domains:
      - geo_location
```

## Events

`adsb_receiver_aircraft_entered` and `adsb_receiver_aircraft_left` fire when an
aircraft enters or leaves the radius, or is no longer received.

```yaml
alias: Low aircraft nearby
triggers:
  - trigger: event
    event_type: adsb_receiver_aircraft_entered
conditions:
  - condition: template
    value_template: "{{ (trigger.event.data.altitude_ft or 99999) < 5000 }}"
actions:
  - action: persistent_notification.create
    data:
      message: >-
        {{ trigger.event.data.callsign or trigger.event.data.icao }}
        ({{ trigger.event.data.aircraft_type }}),
        {{ trigger.event.data.distance_km }} km
mode: queued
```

Event data: `icao`, `callsign`, `registration`, `aircraft_type`, `route`,
`squawk`, `altitude_ft`, `speed_kt`, `vertical_rate_fpm`, `heading`,
`on_ground`, `mlat`, `distance_km`, `bearing`, `entry_id`. Values the receiver
does not know are empty.

## License

MIT. Not affiliated with Plane Finder or any other receiver project.

# API and Integration Contract

**Status:** Technical reference — implementation-derived

**Version:** 1.9.16 (2027-01-01 documentation review)

**API status:** Public Home Assistant-facing services and entities are supported contracts; internal coordinator/cube methods are implementation details and may change.

**Language:** English; German counterpart: [API.de.md](de/API.md)

This document describes the public Home Assistant-facing API of `maxcube_local`. It does not describe undocumented Cube firmware commands or private storage values.

## Contract status

- Stable: config-entry setup, entity platforms, reconnect, get/set/copy schedule and diagnostics field categories listed here.
- Confirmation required: reboot and all schedule writes that send radio telegrams.
- No guarantee: live radio acknowledgement, 8–13 switch-point support and hardware acceptance of room changes.
- Internal: coordinator methods, cache field names and Cube transport helpers may change without a public API promise.
- Security: the MAX! wire protocol is unauthenticated; run it only on a trusted LAN/VLAN.

## Home Assistant entities

The integration exposes the following entities:

| Platform | Purpose |
|---|---|
| Climate | radiator thermostats, wall thermostats and target/mode/preset state |
| Sensor | measured temperature, valve position, radio duty cycle and free memory slots |
| Binary sensor | battery, setup/error/link/data-reception state and window contacts |
| Button | Cube reboot and wall-thermostat display mode |
| Reconnect action | read all state again after closing the current Cube connection |

Entity IDs are derived from Home Assistant room/device names. RF addresses and serial numbers remain internal identifiers and must not be published in issues or logs.

## Reconnect service

`maxcube_local.reconnect`

Reconnects the selected config entry and reads the Cube state again. It is read-only; it does not reset, reboot or delete devices.

Optional field:

- `entry_id`: config entry to reconnect. It may be omitted when a single entry is in use.

## Reboot service

`maxcube_local.reboot`

Reboots the selected Cube through a serial-validated maintenance command. Required field:

- `entry_id`: config entry for the Cube.

This is a write operation with brief Cube downtime. It is not a factory reset and is not pairing or device deletion. The same implementation is available through the Reboot button entity.

## Schedule services

### `maxcube_local.get_schedule`

Targets a radiator thermostat climate entity and returns the current weekly schedule.

### `maxcube_local.set_schedule`

Targets one or more radiator thermostat climate entities.

Supported fields:

- `days`: list of weekdays;
- `periods`: periods for the selected days;
- `by_day`: independent periods for each weekday;
- `dry_run`: validate without sending a radio command.

The last period must end at `24:00`. Temperatures use 0.5 °C steps. The service refuses a write when the radio duty limit would be exceeded or when the target is not a radiator thermostat.

### `maxcube_local.copy_schedule`

Copies a source radiator thermostat schedule to target radiator thermostats.

Fields:

- `source`: source climate entity;
- `targets`: target climate entities;
- `days`: optional subset of weekdays.

## Schedule card

The optional Lovelace card `custom:maxcube-schedule-card` is registered as a frontend resource. It exposes a single source/target radiator selection, day selection, copy and local schedule editing. It calls `maxcube_local.set_schedule` and does not implement a separate Cube protocol.

Card fields:

- `entity`: optional single climate entity;
- `entities`: optional entity list;
- `title`: optional card title;
- `size`: `small`, `medium` or `large`.

Card writes remain subject to schedule validation, dry-run, duty-cycle and read-back rules.

## Climate state contract

The immutable `CubeSnapshot` contains:

- Cube serial, firmware, duty cycle and free memory slots;
- one `DeviceState` per RF address;
- room names keyed by room ID;
- queue, pending-telegram and link-loss observations.

A `DeviceState` exposes:

- RF address, kind, serial, name and room ID;
- battery raw/held state;
- mode, target and actual temperature;
- valve position;
- window state;
- comfort, eco, minimum and maximum temperatures;
- weekly schedule;
- initialized/error/link/stale status.

`None` means unknown or not reported. The integration does not invent a missing actual temperature or target.

## Missing-M and name cache contract

When `M:` is missing, semantically empty or unreadable:

- `m_message_missing=True` is set;
- C/L fallback can create conservative devices;
- the last complete M layout remains in memory if available;
- the last complete M Base64 payload and serial-keyed device names are stored locally;
- a complete M payload replaces generic names and room hints;
- an explicit Home Assistant `name_by_user` overrides the cached or complete M name.

The persistent data shape is:

```text
m_message: complete Base64 M payload or empty
device_names: {device serial: original or cached name}
saved: UTC timestamp
```

Storage is local to the Home Assistant config entry. Serial numbers, names and room names must be redacted before public support material.

## Rebuild and write safety

- Poll and command Cube I/O are serialized in one executor worker.
- Cubes accept one TCP client; standing connections are not retained.
- Registry cleanup requires a complete, stable device list seen in three consecutive polls.
- M names and fallback names never cause a device write.
- Pairing, reset, factory reset and raw metadata writes are not exposed.
- A stale snapshot is not sent back as a confirmed write; read-back is a refresh only.

## Diagnostics

Diagnostics expose operational counters and trust state, not raw serials/names/IPs:

- current M missing state;
- consecutive missing-M polls;
- stable complete-M poll count;
- stable device-list age;
- duty cycle and free memory slots;
- empty L answers and pending/acknowledged/rejected telegram counts;
- link-loss and stale-device observations.

## Compatibility

- Minimum declared Home Assistant core: 2025.3.
- Dependency: `maxcube-api>=0.4.3`.
- Home Assistant-native name overrides remain stable across reconnects and fallback cache use.
- Cube room/device metadata remains separate from Home Assistant Registry identity; names and RF addresses are not used as access credentials.

# MAX! Cube Protocol Specification

**Status:** Technical reference — living document

**Version:** 1.9.14

**Date:** 2026-12-18
**Language:** English; German counterpart: [MAX-CUBE-PROTOCOL-SPECIFICATION.de.md](de/MAX-CUBE-PROTOCOL-SPECIFICATION.md)

> **Scope note:** This document describes the locally implemented eQ-3/ELV MAX! Cube TCP/UDP protocol and the behaviour of this integration. It is not an official eQ-3 specification. Vendor documentation is incomplete and some fields differ between firmware versions. An item is labelled **Official/vendor-derived**, **implementation-derived**, **live-tested**, or **assumption/unknown**. No secrets, stream URLs, private IP addresses, device serial numbers or personal identifiers are included.

## Executive summary

The MAX! Cube protocol is a line-oriented TCP/UDP protocol for a local Cube gateway. The primary use case is:

1. connect to the Cube on TCP port `62910`;
2. receive the initial `H:`, `M:`, `C:` and `L:` state;
3. poll with short TCP sessions;
4. send Base64-encoded radio commands with `s:`;
5. correlate the outgoing command with `L:` and `S:` responses;
6. rediscover a Cube at a new IP address through UDP port `23272` when necessary.

The best-supported subset is:

- device discovery;
- `H:`, `M:`, `C:`, `L:` and `S:` parsing;
- room and device metadata;
- climate, valve, battery and link status;
- temperature, mode and weekly-programme commands;
- display-mode commands for wall thermostats;
- reboot datagrams;
- conservative registry cleanup;
- stale-state, retry and radio-duty-cycle handling.

The weakest areas are pairing (`n:`/`N:`/`x:`), cloud/remote/crypto messages and several L-frame or C-frame fields whose meaning is firmware-dependent.

**Overall quality rating:** **B — production-ready for the documented read/write subset, not a complete vendor-grade protocol implementation.**

## Table of contents

1. [Scope and trust levels](#scope-and-trust-levels)
2. [Terminology and object model](#terminology-and-object-model)
3. [Architecture](#architecture)
4. [Transport and network](#transport-and-network)
5. [Frame grammar](#frame-grammar)
6. [Device discovery](#device-discovery)
7. [H: Hello](#h-hello)
8. [M: metadata](#m-metadata)
9. [C: configuration](#c-configuration)
10. [L: live state](#l-live-state)
11. [S: command status](#s-command-status)
12. [Outgoing radio commands](#outgoing-radio-commands)
13. [Pairing and less common messages](#pairing-and-less-common-messages)
14. [State and synchronization](#state-and-synchronization)
15. [Error handling and recovery](#error-handling-and-recovery)
16. [Registry and entity behavior](#registry-and-entity-behavior)
17. [Security and privacy](#security-and-privacy)
18. [Interoperability](#interoperability)
19. [Gap analysis](#gap-analysis)
20. [Quality assessment](#quality-assessment)

---

## Scope and trust levels

| Label | Meaning |
|---|---|
| **Vendor-derived** | Described by protocol/community/vendor-facing references, with known caveats. |
| **Implementation-derived** | Directly implemented and unit-tested by this repository. |
| **Live-tested** | Observed against a real Cube or real Home Assistant installation. |
| **Assumption** | Plausible interpretation, not sufficiently validated. |
| **Open gap** | No compatible implementation evidence is sufficient. |

### Evidence sources

Primary local sources:

- `custom_components/maxcube_local/cube.py`
- `custom_components/maxcube_local/linkstatus.py`
- `custom_components/maxcube_local/coordinator.py`
- `custom_components/maxcube_local/snapshot.py`
- `custom_components/maxcube_local/schedule.py`
- `custom_components/maxcube_local/telegram_log.py`
- `custom_components/maxcube_local/discovery.py`
- `custom_components/maxcube_local/button.py`
- `tests/` and `tests_ha/`
- `docs/ENGINEERING.md`
- `docs/RUNBOOK.md`
- `CHANGELOG.md`

Secondary/reference sources:

- [Bouni `max-cube-protocol` repository](https://github.com/Bouni/max-cube-protocol)
  - [Protocol overview](https://github.com/Bouni/max-cube-protocol/blob/master/protocol.md)
  - [H message](https://github.com/Bouni/max-cube-protocol/blob/master/H-Message.md)
  - [M message](https://github.com/Bouni/max-cube-protocol/blob/master/M-Message.md)
  - [C message](https://github.com/Bouni/max-cube-protocol/blob/master/C-Message.md)
  - [L message](https://github.com/Bouni/max-cube-protocol/blob/master/L-Message.md)
  - [S message](https://github.com/Bouni/max-cube-protocol/blob/master/S-Message.md)
- The implementation's `maxcube-api` dependency
- Live hardware observations documented in this repository

The vendor source is incomplete and explicitly notes firmware-dependent uncertainty. This document therefore never converts an uncertain field into a guaranteed fact.

---

## Terminology and object model

| Object | Meaning |
|---|---|
| **Cube** | MAX! LAN gateway, hub and radio bridge. |
| **Radiator thermostat** | Device type 1 or 2; climate, valve and weekly schedule. |
| **Wall thermostat** | Device type 3; room temperature, setpoint and wall display mode. |
| **Window/door contact** | Device type 4; open state where reported. |
| **Eco/push-button device** | Device type 5; limited support. |
| **Room** | Logical MAX! room containing a set of devices. |
| **Room/Group RF address** | Three-byte hexadecimal group address used in commands. |
| **Device RF address** | Three-byte hexadecimal identity used in `L:` frames and direct commands. |
| **Serial number** | Ten-character Cube/device serial; used for Cube identity and persistent registry identity. |

The Cube serial, device RF address and room ID have different scopes. A device RF address should not be interpreted as a stable network address or authentication credential.

---

## Architecture

```text
Home Assistant entities/services
        |
        v
Coordinator (single worker)
        |
        v
LinkStatusMaxCube / maxcube-api
        |
        +-- UDP discovery: 23272
        +-- TCP data:      62910
        |
        v
MAX! Cube LAN gateway
        |
        v
868 MHz MAX! radio devices
```

The integration uses one dedicated worker thread for Cube I/O. Polls, commands and disconnects are serialized to prevent overlap on the Cube's single-client TCP port. A standing TCP connection is deliberately not retained for normal operation.

---

## Transport and network

### TCP data connection

- Default port: `62910`.
- Connection model: one short connection per poll.
- Poll interval: 60 s default; range 30–600 s.
- The connection is opened, state is read, and the connection is closed again.
- The Cube is treated as a one-client gateway; a standing connection can block the MAX! app and discovery workflows.
- Factory address `192.0.2.1` is not accepted as a persistent configured address merely because discovery sees it.

### UDP discovery

- Discovery socket port: `23272`.
- Discovery datagram has the `eQ3Max`/identification shape described below.
- The socket replies to the sender port.
- Discovery times out after approximately 2 s.
- Data-port reachability is checked for 3 s before a candidate address is adopted.
- Rediscovery is rate-limited to 300 s by default.

### Session/retry behavior

- A refused or reset TCP connection is retried once after 1 s.
- A timeout is not repeated.
- Backoff sequence for blocked connects: 5, 10, 20, 40, 60 s, capped by the configured poll interval.
- Device I/O has no standing keepalive in the main implementation.
- Shutdown is guarded by a synchronous flag before awaits begin.

**Trust level:** High for implemented behavior; medium for vendor-specific timeout values outside local tests.

---

## Frame grammar

### General TCP line grammar

A line starts with a one-character type and colon:

```text
H:<fields>\r\n
M:<index>,<count>,<base64>\r\n
C:<rf-address>,<base64>\r\n
L:<base64>\r\n
S:<duty>,<result>,<free-slots>\r\n
A:<acknowledgement>\r\n
N:<...>\r\n
n:<...>\r\n
x:<...>\r\n
q:\r\n
s:<base64>\r\n
l:\r\n
c:<rf-address>\r\n
m:<index>,<data>\r\n
z:\r\n
T:<...>\r\n
U:<...>\r\n
V:<...>\r\n
Z:<...>\r\n
a:<...>\r\n
B:<...>\r\n
G:<...>\r\n
J:<...>\r\n
P:<...>\r\n
O:<...>\r\n
V:<...>\r\n
W:<...>\r\n
d:<...>\r\n
e:<...>\r\n
f:<...>\r\n
g:<...>\r\n
j:<...>\r\n
o:<...>\r\n
p:<...>\r\nv:<...>\r\nw:<...>\r\n```

The project implements and tests only a subset. Unknown message letters must not be silently interpreted by a compatible implementation.

### Base64

`M:`, `C:` and `L:` payloads are Base64. `S:` is a textual CSV status. `s:` sends a binary  base64-encoded radio frame.

### Radio duty cycle

Duty cycle is a percentage of a 1-hour 1% rule. The Cube reports 0–100%, with `FF` meaning 100% in `S:` status. The integration refuses temperature/program writes at/above 90%.

---

## Device discovery

### UDP discovery request

The discovery request is a 25-byte? NO, not fully determined shape:

```text
"eQ3Max" + "*" + 0x00 + 10 serial wildcards + "I"
```

The exact variant is implemented in `discovery.py`. Discovery answers are not authenticated.

### Discovery reply

A reply starts with `eQ3MaxAp`; the serial is read from a fixed offset and must match `[A-Z0-9]{10}`.

### Rejection conditions

- malformed serial;
- serial mismatch with an existing entry;
- unreachable data port;
- `0.0.0.0`, factory-address-only candidates;
- UDP port 23272 already owned by another process.

**Trust level:** High for implementation, medium for vendor authentication (none exists in this protocol).

---

## H: Hello

### Format

Vendor-derived shape:

```text
H:<serial>,<rf-address>,<firmware>,<unknown>,<http-id>,<duty-hex>,<free-slots-hex>,<cube-date>,<cube-time>,<cube-state>,<ntp-counter>
```

### Field table

| Field | Encoding | Meaning | Trust |
|---|---|---|---|
| Serial | 10 ASCII chars | Cube identity | High |
| RF address | 6 hex chars | Cube radio address | High |
| Firmware | 4 hex chars | Firmware string, e.g. `0113` | Medium/high |
| Unknown | 8 hex chars | Vendor field, no stable meaning | Low |
| HTTP connection ID | 8 hex chars | Vendor/session field | Low |
| Duty cycle | 2 hex chars | Radio duty cycle 0–100% | High |
| Free memory slots | 2 hex chars | Free radio/config memory | Medium/high |
| Cube date | 6 hex chars | YYMMDD | Medium |
| Cube time | 4 hex chars | HHMM | Medium |
| State/timezone fields | Variable | Vendor-specific | Low |
| NTP counter | 4 hex chars | Vendor-specific | Low |

### Implementation behavior

- Serial is required for persistent identity.
- An empty H serial must not remove the known Cube hub identifier.
- Duty cycle and free slots are updated on every poll.
- Other fields are not relied on for device identity or write decisions.

**Example (masked):**

```text
H:KEQ******4,097f2c,0113,00000000,477719c0,00,32,0d0c09,1404,03,0000
```

---

## M: Metadata

### Format

```text
M:<index>,<count>,<base64-payload>
```

- `index` is 2-digit or decimal-framed block index.
- `count` is total block count.
- `base64-payload` is one block.
- The last block is complete only at `index = count - 1`.
- A broken, unreadable or partial M does not replace the remembered complete list.

### Base64 payload structure

Vendor-derived structure:

```text
unknown 2 bytes
room count 1 byte
rooms:
  room id 1 byte
  room name length 1 byte
  room name UTF-8/string
  group RF address 3 bytes

device count 1 byte
devices:
  device type 1 byte
  RF address 3 bytes
  serial number 10 bytes
  device name length 1 byte
  device name variable length
  room id 1 byte
```

### Device type codes

| Code | Type |
|---|---|
| 0 | Cube |
| 1 | Radiator thermostat |
| 2 | Radiator thermostat Plus |
| 3 | Wall thermostat |
| 4 | Window/door contact |
| 5 | Push button/Eco switch |

**Trust level:** High for parsing and tested synthetic frames; medium for vendor payload layout fields not covered by live data.

### Implementation behavior

- Complete M lists rebuild `rooms` and `devices`; stale devices are not accumulated.
- Existing objects with the same RF address and device type retain live `L:` values.
- Empty, unreadable or fragment M lists set `m_message_missing=True`.
- The last complete Base64 payload is cached and restored after restart.
- Automatic registry removal waits for 3 identical complete M lists.
- A device can still be manually removed while the list is untrusted.

**Known gap:** the 2-byte M payload header and some vendor fields remain only partially documented.

---

## C: Configuration

### Format

```text
C:<rf-address hex>,<base64-payload>
```

A C message is configuration for one device.

### Known thermostat fields

| Relative offset | Length | Meaning | Encoding | Trust |
|---|---:|---|---|---|
| 12 | 1 | Comfort temperature | `value / 2` °C | Medium/high |
| 13 | 1 | Eco temperature | `value / 2` °C | Medium/high |
| 14 | 1 | Maximum setpoint | `value / 2` °C | Medium/high |
| 15 | 1 | Minimum setpoint | `value / 2` °C | Medium/high |
| 16 | 1 | Temperature offset | `(value / 2) - 3.5` °C | Medium |
| 17 | 1 | Window-open temperature | `value / 2` °C | Medium |
| 18 | 1 | Window-open duration | `value * 5` minutes | Medium |
| 19 | 1 | Boost duration and valve opening | 3 MSB duration; 5 LSB valve % | Medium |
| 1A | 1 | Decalcification weekday/hour | 3 MSB day; 5 LSB hour | Medium |
| 1B | 1 | Maximum valve setting | `value * 100 / 255` % | Medium |
| 1C | 1 | Valve offset | `value * 100 / 255` % | Medium |
| 1D–FF | 182 | 7-day weekly programme | 26 bytes/day; 13 words/day | Medium/high |

### Schedule word format

Each temperature/time word is 16 bits:

```text
7 MSB: temperature in °C * 2
9 LSB: until time in 5-minute units
```

- Valid temperature range: 4.5–30.5 °C.
- 24:00 is a time value of 288 5-minute units.
- At most 7 periods per device/day in this implementation.
- Day order is Saturday–Friday in the wire format, converted to weekday names by the integration.

**Unverified:** 8–13 entry forms, 6-entry upper- and lower-half behavior and some day/week limits.

---

## L: Live state

### Submessage framing

The Base64-decoded `L:` payload consists of submessages:

```text
[length-byte][RF-address 3 bytes][RF/type-specific fields]
```

The complete submessage length is `length-byte + 1` bytes.

A bad length byte stops the rest of that `L:` message. Earlier complete submessages remain usable.

### Common offsets

| Offset in submessage (length excluded in implementation notes) | Field | Trust |
|---:|---|---|
| 1–3 | RF address | High |
| 5–6 | flags/status bytes | Medium/high |
| 7 | valve position | High/live verified |
| 8 | target temperature byte | High |
| 9–10 | 9-bit actual temperature/date value | Medium/live behavior |
| 11 | time-until value or wall thermostat temperature | Medium |
| 12 | wall thermostat actual temperature low byte | Medium |

### Flags1/flags2

The two flag bytes contain implementation-confirmed bits:

- battery low;
- initialized;
- error;
- link/error status;
- mode;
- answer/status.

The exact bit layout for every firmware remains empirical. Raw bytes are kept internally for diagnostics and exposed in redacted/hex form only.

### Radiator thermostat

- Valve position: byte at offset 7.
- Target temperature: `(byte8 & 0x7F) / 2`.
- Mode: low 2 bits of byte 6.
- Actual temperature:

```text
(LSB of byte 9? 9-bit MSB from byte 9 bit 0) + byte 10
value / 10 °C
```

Behavior constraints:

- a value of `0` is missing, not 0.0 °C;
- the protocol says actual temperature sometimes appears in auto mode and may appear after valve/setpoint activity;
- if a wall thermostat belongs to the room, its measured temperature can be what the heater reports;
- offset 9/10 can also hold date-until data, so full byte 9 must not be treated as temperature.

**Trust:** medium. Live hardware showed non-zero values after certain activity, but the exact trigger remains firmware-/radio-dependent.

### Wall thermostat

The wall thermostat actual temperature is 9-bit:

```text
MSB = byte 8 bit 7 mapped to 9th bit
LSB = byte 12
actual-temperature = 9-bit-value / 10 °C
```

**Trust:** medium/high for the tested wall thermostat frame layout.

### Window/door contact

- open/closed bits come from flags2 low 2 bits;
- a 6-byte submessage without flags2 yields unknown rather than closed;
- stale status is separated from current device data.

**Trust:** high.

---

## S: Command status

### Format

```text
S:<duty-hex>,<result>,<free-slots-hex>
```

Example:

```text
S:26,0,31
```

Means: duty cycle 38%, command processed, 49 free memory slots.

### Values

| Field | Meaning | Trust |
|---|---|---|
| Duty cycle | Hex % 0–100; `FF` means 100% | High/live-tested |
| Result | `0` processed, `1` discarded | High/live-tested |
| Free slots | Hex memory slot count | Medium/high |

The protocol has no queue-length field. `pending_telegrams` is locally tracked, not a Cube queue count.

### Correlation

- Sent telegrams are stored for a short history.
- `L:` acknowledgement marks pending messages as acknowledged.
- `S:` result `1` marks pending/oldest sent telegrams rejected.
- Ack is device-address correlation, not a full end-to-end delivery guarantee.

---

## Outgoing radio commands

### Temperature and mode

The outgoing frame contains:

- base string;
- target RF address;
- room number;
- 1 byte combining temperature and mode.

Temperature byte:

```text
temperature × 2 in 7 MSB
mode in 2 LSB
```

Mode codes:

| Mode | Code |
|---|---|
| Auto | 0 |
| Manual | 1 |
| Vacation | 2 |
| Boost | 3 |

### Display command

Command `82` changes what a wall thermostat displays:

| Value | Meaning |
|---|---|
| `00` | setpoint |
| `04` | measured current temperature |

The integration cannot confirm the currently shown mode by readback.

Flag bytes select the addressing: `000440000000` (flag `04`) acts as a room group command and reaches all
thermostats with that room ID; `000040000000` (flag `00`) addresses the single device. The integration uses
flag `00` in the unreleased version (candidate fix, medium confidence: two commands in a small sample, no
other room changed within 6 minutes; see `ENGINEERING.md`, section 11). The mode bits stay in the value,
for example 21.5 °C in Manual is 43 + 64 = 107 (`6B`).

### Weekly programme

Command `10` writes a day. A 16-bit temperature/time word is:

- 7 MSB: temperature × 2;
- 9 LSB: time as 5-minute units since midnight.

Only 7 entries fit in one command; the implementation supports a 13-entry upper/lower split with an empirical protocol rule.

**Trust:** medium/high for 7-point baseline, low for less commonly used 8–13-point device-specific forms.

### Partner/group commands

Vendor-derived commands include:

- `20`: add link partner;
- `21`: remove link partner;
- `22`: set room/group address;
- `23`: remove room/group address;
- partner device type codes 1–5.

These commands are not implemented as public integration actions and should not be used without real-Cube verification.

### Reboot datagram

UDP broadcast datagram:

```text
eQ3MaxAp + magic? + serial + R
```

The integration sends it only to port `23272` and validates the serial format. It is treated as fire-and-forget.

**Trust:** implementation-derived, medium.

---

## Pairing and less-common messages

The following vendor message classes are documented in community protocol sources but not implemented as first-class features:

| Letter/Message | Vendor interpretation | Status |
|---|---|---|
| `A:` | acknowledgement | Partially seen/implementation-dependent |
| `N:`/`n:`/`x:` | inclusion/pairing/cancel pairing | Open gap |
| `D:`/`d:` | decryption | Excluded |
| `E:`/`e:` | encryption | Excluded |
| `F:`/`f:` | NTP server | Open gap |
| `Q:`/`q:` | quit/disconnect | `q:` used locally in async client |
| `T:`/`t:` | delete device | Not implemented |
| `U:`/`u:` | URL/configuration | Not implemented |
| `V:`/`v:`/`W:`/`w:` | time/product activation/push config | Not implemented |
| `Z:`/`z:` | wakeup | Not implemented |
| `a:`/`r:` | reset/other device management | Not implemented; `a:` is not offered because it is a factory reset |
| `B:`/`G:`/`J:`/`P:`/`O:` | credentials/remote/user data | Excluded |

**Rule:** no cloud, credential, pairing or factory-reset command should be added without live hardware verification and explicit operator consent.

---

## State and synchronization

### Startup

1. load saved M payload;
2. connect to the saved host;
3. verify serial;
4. constructor reads H/M/C/L once;
5. first poll reads again;
6. take immutable snapshot;
7. sync names and registry;
8. create entities.

### Poll

1. increment poll count;
2. open TCP data connection;
3. receive H/M/C/L/S responses;
4. copy library objects to a frozen snapshot;
5. update stale status and battery hold;
6. run M stability counter;
7. close connection.

### Device removal

Automatic registry removal requires:

- no `m_message_missing`;
- at least 3 identical complete M lists;
- a non-empty list;
- a known Cube serial fallback if the H serial temporarily disappears.

A manual registry deletion stays available while the list is untrusted.

### Write/read-back

- write state is queued and serialized;
- read-back refreshes HA state, but it is not hardware acknowledgement;
- commands are merged for 2 s to avoid rapid stale snapshots;
- the Cube may take several seconds to reflect a command.

Observed behaviour after a command (2026-11-25, one thermostat, and 2026-12-04, office and living room;
both series restored to their starting values):

- a setpoint change is visible in the read-back after about 2 s to 4 s on 2026-11-25, but on
  2026-12-04 the radiator thermostats needed about 1 to 3 min for the setpoint and the actual temperature
  to appear in the regular poll;
- after a setpoint command, the radiator thermostat reports no actual temperature (null) for 1 to 3 min,
  then a value; the wall and children's-room thermostats report one without a command;
- a setpoint command can change the setpoint of a thermostat in another room (three cases, one series,
  both directions; medium confidence). A candidate cause is the group flag `04` (see Outgoing radio commands); a room-code mismatch between `C:` and `M:`
  is a hypothesis only. See `ENGINEERING.md`, section 11.

**Trust:** high for implementation behavior and the actual-temperature gap; medium for physical radio
timing and for cross-room effects.

---

## Error handling and recovery

### Communication

| Event | Effect | Recovery |
|---|---|---|
| Connection refused/reset/broken pipe | poll fails; retry once | 1 s retry |
| Timeout | poll fails; no repeat | rediscovery/backoff |
| Wrong serial | entry is not mixed with another Cube | reload/rediscovery/reconfigure |
| Empty M | devices retained, repair hint after 3 polls | wait for complete M |
| Empty H serial | known Cube hub retained | fallback to entry serial |
| Changed IP | rediscovery by serial | update saved host and reload |
| `S: result=1` | command discarded | translated warning/error |
| Duty >=90% | write refused | wait for duty fall below 80% |

### `S:` result

- `0`: processed.
- `1`: discarded.
- Other values: invalid or ignored.

### Registry errors

- partial M list: no automatic deletion;
- complete identical M list: stable counter;
- empty list: no trust;
- manually deleted orphan: allowed while list is untrusted.

---

## Registry and entity behavior

### Identity

- Cube identity: serial number in config entry and device registry.
- Device identity: RF address.
- Room name: M data.
- IP address: only data, not identity.
- Device and entity IDs stay unchanged through address/identity migration.

### Entity classes

- Climate: radiator/wall thermostat.
- Sensor: temperatures, valve, duty, free slots.
- Binary sensor: battery, setup, radio link, data reception.
- Button: Cube reboot, wall display mode.
- Reconnect action: close/re-read.

### State caveat

The climate entity reports actual temperature only when it is present in `L:`. A missing frame is not converted to 0 °C.

---

## Security and privacy

- UDP discovery is unauthenticated.
- TCP payloads contain no authentication beyond link scope in the implementation.
- Serial numbers are redacted from diagnostics/errors.
- Device names and room names are redacted from diagnostics.
- Raw telegram hex and RF addresses are not published; diagnostics use SHA-256 prefixes.
- Stored M payload may contain room/device names and RF addresses but is stored in the HA entry, not in public docs.
- Pairing, reset and raw cloud/credential commands are not exposed.
- A duplicate or forged Cube response can only be detected by serial mismatch if the serial is present.

---

## Interoperability

### Home Assistant

- Minimum declared core: 2025.3.
- Current quality scale: Gold; strict async dependency and strict typing remain design goals.
- Read-only snapshot pattern avoids mutating library objects between polls.
- `async_cube_call` serializes Cube calls.

### Other implementations

Compatible concepts exist in:

- maxcube-api/Python;
- FHEM;
- openHAB;
- max-cube JavaScript/C#/Perl/Python implementations;
- vendor MAX! desktop software.

Implementation differences include:

- duty-cycle limits;
- H/M/L offset interpretation;
- standing TCP connection vs. one connection per poll;
- pairing support;
- room/address correction behavior;
- 0 °C handling;
- registry cleanup behavior.

### Interoperability rule

An implementation should never assume that another MAX! client leaves the Cube connection idle. The safest local implementation is short-session plus one-worker serialization.

---

## Gap analysis

| Missing information | Likely cause | Research route | Integration risk |
|---|---|---|---|
| Full H field semantics for indexes 3–11 | No vendor spec and no live cross-firmware tests | Capture H frames across firmware versions | Medium |
| Exact L bit layout for all device types | Community docs are partial; firmware differs | Live L/M/C capture for all models | High |
| Pairing `n:`/`N:`/`x:` | Security/safety and device model complexity | Admin-only bench, no live writes | High |
| `A:` message format | Vendor not implemented | Capture setup/command replies | Medium |
| `D:`/`E:` crypto | Cloud/remote protocol exclusion | Vendor protocol decompilation or real capture | High |
| `R:`/factory reset | Destructive and not necessary | No live reset test | High |
| `T:` device deletion | Destructive; no live pairing | Captured delete command plus backup | High |
| Date/until encoding edge cases | Vendor date layout has uncertain firmware behavior | Real vacation/schedule captures | Medium |
| 8–13 weekly-program entries | S vendor rule differs from normal 7 | Real Cube write test with each mode | Medium/high |
| All state flag meanings | Bits differ across firmware/device | Real L-frame corpus | Medium/high |
| UDP reboot datagram | Reply/failure semantics not standardized | Controlled reboot in lab | Low/medium |
| Firmware 1.1.3 vs modern firmware | Protocol may have evolved | 2+ Cube firmware samples | High |
| Standing TCP behavior | deliberately excluded | Controlled 5-minute client coexistence test | Low/medium |
| Multi-Cube on separate subnets | discovery is UDP broadcast | subnet lab test | Medium |

---

## Quality assessment

### Overall grade: **B — Production-ready for the documented subset**

| Dimension | Grade | Reason |
|---|---|---|
| Readable state parsing | A | tested H/M/L/C/S with synthetic and live fixtures |
| Registry safety | A | complete M rebuild, fragment guard, 3-poll hysteresis |
| Poll/reconnect lifecycle | B | robust but a few vendor timeouts remain empirical |
| Command writing | B | tested, but pairing/reset/rare commands are excluded |
| Schedule handling | B | broad implementation, 13-point edge remains unverified |
| Live-temperature handling | B | 9-bit field is implemented; appearance depends on L-frame activity |
| Diagnostics/redaction | A | raw serial/host/name/telegram/RF values are not published |
| Interoperability | B | works with the protocol subset, but firmware variance remains |
| Vendor completeness | D | pairing/cloud/crypto/delete/reset and several message types are not verified |
| Maintainability | B | modular, tested and documented, but no independent vendor spec |

### Trust summary

- **High:** TCP/UDP core, M rebuild, L submessage framing, S status, identity, registry guard, poll serialization.
- **Medium:** C schedule offsets, wall actual temperature, H firmware/free slots, rare L status flags.
- **Low:** pairing, A/D/E/F/J/P/Q/T/U/V/W/a/r/z and all vendor cloud/crypto flows.

## Live recovery case: M loss and C/L fallback (18.12.2026)

### Observed transition

1. The Cube was reachable on TCP port 62910 with firmware 275.
2. A short read-only probe found an empty or missing M configuration and no usable device list.
3. The companion app restored the serial-bound cache layout (6 rooms and 9 devices) with a confirmed metadata write.
4. Subsequent H/M/C/L reads again reported a live M configuration.
5. Home Assistant polls returned target temperatures, schedules, valve positions and actual temperatures where the L frame supplied the 9-bit value.

### Protocol interpretation

- `M:` remains authoritative for names and room/device topology.
- `C:` supplies type/room/serial hints during fallback recovery.
- `L:` supplies live status and may supply target, valve, mode and actual-temperature fields.
- Empty or unknown L fields must remain unknown. A zero radiator actual temperature is not converted into a measured 0 °C.
- A fallback device must never replace or mutate an existing M-derived device object.
- Pairing (`N:`/`n:`/`x:`) is not inferred from C/L and is not implemented as an automatic recovery action.

### Evidence and release

- Live M/C/L recovery is implementation evidence, not a claim that every radiator sends all values.
- HA v1.9.14 is the integration release that documents and implements conservative C/L fallback.
- app-maxcube v1.1.3 provides the guarded, serial-bound remembered-M restore path.
- HACS installation status may lag the GitHub release until HACS refreshes the repository cache.

## Conclusion

A compatible implementation can be produced for the core read/write subset using this repository: short TCP sessions, H/M/C/L/S parsing, immutable snapshots, serialized Cube I/O, the 9-bit temperature fields, stable M-device rebuilding and conservative registry cleanup. It should not claim compatibility for pairing, crypto, remote proxy, raw reset/delete or undocumented command families until hardware evidence exists.

The most important implementation rule is: **when a protocol field is absent or inconsistent, preserve unknown state rather than guessing a value**. This protects thermostats, schedules and the registry from false information.

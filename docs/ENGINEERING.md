# Engineering notes: architecture, failure modes, measurements, quality gates

This page records how the integration works, where its time goes, what can fail and how it
recovers, what is checked automatically, and which options were rejected and why. Numbers are
measured, with date and method. Last updated: 2027-01-01 (API/Lessons-Learned documentation pass; previous release-gate status for 1.9.14–1.9.16 in section 21).

## 1. Architecture and data flow

```
 Home Assistant                       integration "maxcube_local"                      outside
 ───────────────                      ───────────────────────────                      ───────
 climate / services ──► climate.py ──► coordinator.async_cube_call()  (one call at a time)
 poll every 60 s ─────► coordinator._async_poll()  ──────────────────► executor thread
                                                                          │ library maxcube-api
                                                                          ▼
                                                              TCP 62910  ──────────►  MAX! Cube
 config flow ─────────► discovery.discover_cubes()  UDP 23272 broadcast ──────────►  (finds the Cube)
 setup / failed poll ─► coordinator._async_find_new_host()  (serial number, reachable address only)
```

- **One connection per poll.** The Cube accepts a single client. Every poll opens a short connection and
  closes it again, so the MAX! app can use the Cube in between, and each poll starts with a fresh `H`
  message (radio duty cycle, free memory slots). The library is synchronous: every call runs in the
  executor, never on the event loop.
- **Discovery binds UDP 23272 locally.** The Cube addresses its reply to the sender's port, not to an
  arbitrary source port (hardware-verified in `app-maxcube`, `HARDWARE-VERIFY.md` §3). If that port is
  already owned by another process, discovery returns no result instead of sending from a port on
  which the reply can never arrive.
- **Weekly programme:** read from the Cube's `C` messages; written with a message built in `schedule.py`
  (the library's `set_programme` loses half degrees); verified by reading back after about five minutes.
  Since 1.8.1 a day that still differs is resent once; its own follow-up check only warns. Writes are
  refused at 90 % radio duty cycle and the retry obeys the same limit (see §3 and §7).
- **Entities:** climate, sensors, binary sensors, button per Cube; devices that appear later get their
  entities at the next poll (`async_add_devices_as_they_appear`).

## 2. Concurrency and lifecycle

- **Polls, commands, snapshots and disconnect share one dedicated worker thread**
  (`coordinator._async_io_call`, a `ThreadPoolExecutor(max_workers=1)`). An `asyncio.Lock` would be released
  when a Home Assistant task is cancelled while its executor thread still talks to the Cube; the next call
  could then overlap on the single-client port. A second, independent lock keeps a programme write and its
  read-back together. Before 1.4.0 a poll and a command ran in different executor threads and could overlap;
  a cancellation test now proves that even a cancelled call still blocks the next one until it has finished.
  Short connection checks during discovery, the config flow and the UDP reboot use Home Assistant's shared
  executor; they are brief but are not part of this per-entry serialisation.
- **The worker queue is intentionally unbounded.** It belongs to one config entry, every call is awaited
  by its caller and refreshes are debounced by the coordinator. Adding a semaphore around `submit` would
  reintroduce the cancellation bug: it would be released while the worker still holds the Cube's port.
- **Snapshots are copied in the same worker**, so the copy cannot overlap Cube I/O. It is not atomic with
  the poll: identity checks and metadata writes run on the event loop, and another task can queue a command
  in between. Previously the copy ran unlocked in another executor thread and a command could mutate the
  library objects during it.
- **Read-back after a command** is merged for 2 s (Home Assistant's default is 10 s, which left the second
  of two quick changes unseen for that long). It only refreshes Home Assistant's state from the next
  poll; it is **not** a hardware confirmation, and `climate.py` does not validate it. Measured on the
  real Cube on 2026-11-25 (C# gateway, separate connection, `0x40` setpoint): a read started at once
  still showed the old setpoint; a read started about 2 s later showed the new value at about 4 s; a
  third read at about 11 s still showed it. Acceptance therefore takes a few seconds on this
  hardware, so an early read-back can legitimately be stale (see §4).
- **The first refresh reads the Cube twice** (`coordinator.py:157-176`, `:202-226`, `:249-265`,
  `:399-414`; `__init__.py:217`). The `LinkStatusMaxCube` constructor performs a blocking initial
  read; `async_config_entry_first_refresh()` (Home Assistant core 2025.3,
  `helpers/update_coordinator.py:283-308`) then calls `_async_setup()` and immediately
  `_async_refresh()` → `_async_update_data()` → `_async_poll()` → `cube.update()`. This is a one-off
  cost of about 2 × 700 ms at setup, not a repeated read-back. Reusing the constructor data and
  skipping the poll was rejected: it would change identity checking and duty-cycle handling for a
  one-time saving. A regression test counts both reads (`tests_ha/test_integration.py`).
- The entry holds the Cube address in its data; it is reloaded when options change.

## 3. Failure modes and recovery

| Failure | Effect | Recovery / mitigation |
|---|---|---|
| Cube off or restarted | all devices unavailable | polls fail; the Cube is looked up by serial number (every 5 min) |
| **Cube answers from its factory address `192.0.2.1`** (no DHCP lease yet) | 1.3.1 saved this unreachable address; the entry stayed in *retry* for good (observed 2026-11-20) | fixed in 1.3.2: an address is saved only if the data port answers there; the lookup also runs at setup |
| Cube got a new DHCP address | polls fail | found by serial number, saved, entry reloads |
| MAX! app holds the single connection | a poll is refused | one repeat after 1 s (refused/reset only); timeouts are not repeated |
| Poll and command overlap | one is refused | calls are serialised (see above) |
| Duty cycle at 90 % or more | programme writes would be dropped | the service refuses to write; a repair hint appears after ten minutes and clears below 80 % |
| Cube unreachable for more than six hours | all devices unavailable | repair hint (timer from the first failed poll), cleared by the next successful poll |
| Command cannot reach the Cube, or is refused | the user action fails | translated `HomeAssistantError` (`cube_unreachable`, `command_rejected`) |
| Device removed from the Cube | stale device in Home Assistant | removed from the registry after the next reload or restart (the library only adds devices) |
| Empty device list after a failed read | would wipe the registry | an empty list is never trusted |
| **Low-battery flag comes and goes** (observed 2026-11-20: gaps of 1 to 5 minutes for hours on one thermostat) | the sensor and the repair hint flap; an automation with "on for 30 minutes" cannot fire | the report is held for 15 minutes after the last time the Cube sent it (`BatteryHold`) |
| **After a battery change the Cube keeps the device in error for hours** (observed 2026-11-21: `Error` from 09:41 to 11:02, "not initialized" flickering until 13:12) | the status sensors and the repair hint stay on although the thermostat works | none possible: the Cube sets and clears the flags itself while it sets the thermostat up again; the hint text says so |

## 4. Where the time goes (measured)

Method: the integration's own cube class run against the real Cube from the development machine on
2026-11-20 (integration disconnected, so no competition for the single connection), `cProfile` for one poll.

| Action | One connection per poll (as built) | Standing connection |
|---|---|---|
| Poll | median 700 ms (601 to 1699 ms) | 99 ms |
| Set a target temperature | median 900 ms (first call 1.9 s) | 198 ms |
| CPU time of a poll | practically 0 (the time is `connect`/`recv` waits in the executor) | – |

A standing connection would be about 7 times faster, but it locks out the MAX! app and delays the
duty-cycle reading, so it was not built. A user action is read back once: command plus read-back is
about 1.6 s, well below the 2 to 10 s that were the target. Side effect of the benchmark: six
no-change target writes raised the Cube's duty cycle from 4 % to 21 % (it decays by itself).
Identical target temperatures and modes are therefore skipped before a telegram is sent.

Rechecked on the real Cube on 2026-11-25 with the app's own `CubeGateway` (room 2, `0x40`
`setpoint 17.0 → 17.5 °C`, restored to 17.0 °C afterwards): `S: dutyCycle=3`, immediate read
`Permanently / 17.0`, read started about 2 s later `Permanently / 17.5` at +4.1 s, third read
still `17.5` at +10.8 s; restore read `17.0` after 6 s. **BEOBACHTUNG:** the Cube's reported
state lags a setpoint command by a few seconds. **INFERENZ:** the 2 s debounce is a pragmatic
state refresh, not a confirmation; a stale value in the first read is expected and the later
poll corrects it. No code change was made (P3 closed as documented behaviour).

## 5. Quality gates (all run in CI)

| Judge | Gate | Result |
|---|---|---|
| Ruff (E, W, F, I, B, C4, UP, SIM, RET, PL, C901, ANN) | no findings | pass (tests are exempt from PLR2004, PLC0415 and ANN) |
| MyPy with the real Home Assistant types | no errors | pass |
| pytest, unit tests (Python 3.12, 3.13) | all pass | 175 passed, 2 xfailed (local recheck 2026-11-25) |
| pytest in a real Home Assistant core (2025.3 and 2026.2) | all pass | 128 passed in each for 1.8.3; 147 passed locally for 1.8.6 (HA 2026.10.4, 2026-11-25) |
| Coverage (both suites combined) | at least 95 % | 96.43 % |
| hassfest, HACS validation | valid | pass |
| xenon | absolute B, modules A, average A | pass |
| CodeQL (security-and-quality) | no new alerts | pass |
| Home Assistant Quality Scale | `quality_scale.yaml` | Gold; Platinum open (`async-dependency`, `strict-typing`) |

Rechecked locally on 2026-11-25 for 1.8.6: Ruff clean, Xenon clean (`--max-absolute B`), MyPy clean
with the real Home Assistant types, 175 unit tests passed (2 xfailed), 147 Home Assistant tests passed,
`node --check` clean and `git diff --check` clean. CI additionally runs Hassfest and HACS `validate`,
both green for 1.8.5 (1.8.6 pending).

Not available locally: SonarQube, Semgrep, py-spy and Scalene. A live Cube test was possible on
2026-11-25: the integration is loaded in HAOS (log level now `WARNING` after the investigation), and raw `s:` telegrams were observed
in the log. It showed that five devices had wrong internal room IDs in their `C:` configuration, which coupled
setpoint commands between rooms. Correcting those IDs with `0x22` is a Cube configuration change, not
part of the integration code. The reading of flag `04` as a room address in this section was corrected
on 2026-12-04: flag `04` acts as a room group command (section 11).
**Historical (2026-11-25):** this describes the state of that day. The room-code check of 2026-12-04
found no mismatch (section 12).

## 6. Decisions and rejected options

- **Standing connection:** rejected (see 4).
- **Rewriting the library as an asynchronous client:** strategic option (Platinum `async-dependency`, removal of
  devices at run time); needs tests at the real Cube.
- **Link-status diagnostics from a contributor (pull request #3):** released in 1.4.0 after the rebased
  version in #17 and the origin/licence question were resolved; the current diagnostics page documents it.
- **Mode changes in 1.8.3:** a target temperature, `off`, `heat` and temperature presets all send a
  combined `MANUAL` + setpoint command. `off` is `MANUAL` at 4.5 °C; `heat` restores the last real setpoint
  (programme setpoint, then comfort setpoint as fallback). `set_target_temperature` alone leaves `AUTO`
  in place and the programme overwrites the value at the next poll.
- **Two protocols, one local transport:** `B:/G:/J:/P:/O:/V:/W:` and `g:` belong to the HTTP remote proxy
  of the MAX! Cloud (shut down since 2023-07-01) and are deliberately not implemented here. `e:/d:` are
  real TCP commands of the desktop app, but this integration does not use them as a cloud transport.
  Everything here talks local TCP/UDP to the Cube.

## 7. Open items

- Platinum rules `async-dependency` and `strict-typing`.
- The single retry for a weekly programme projects the radio cost of its days, but still uses the
  duty cycle of the last poll; another Cube call can raise it before the resend. Low residual risk.
- `split_l_entries` stops at a bad length byte without resync; the rest of that `L` message is discarded.
  Documented and covered by a test, not changed (K2).
- A day with 8..13 switch points is refused: one telegram carries seven, and although the original
  app sends a second one with six and a flag in byte 10 bit 4, the Cube's acceptance of that second
  telegram is not verified. Changing the seven-point limit is a hardware-verification task.
- A short `L` entry leaves the device mode unknown; Home Assistant requires an `hvac_mode`, so the
  entity currently reports `AUTO`. Holding the last known mode would change automation semantics and
  needs a product decision.
- Partial failures when writing several targets from the schedule card leave all affected days
  marked as changed, so already confirmed targets may be written again. Per-target error tracking is
  a UI change, not a radio-safety fix.
- Pairing (`n:`/`N:`/`x:`) is a product decision for 1.9.0 with an admin guard and a polling pause, not a
  quickwin. The Cloud remote proxy and `e:`/`d:` as cloud transport stay excluded (see §6).

## 8. Closed: P3 read-back and the double read at setup (2026-11-25)

- **Line-number correction:** `climate.py:407` is `await self._set_mode(MAX_DEVICE_MODE_BOOST)`.
  The refresh calls are `climate.py:450` (setpoint) and `:459` (mode), both
  `await self.coordinator.async_request_refresh()`.
- **Read-back purpose:** refresh Home Assistant's state, not confirm the radio telegram. No code
  path compares the read-back value with the requested one or raises on a mismatch. The hardware
  measurement in §4 shows why: on a real Cube the new setpoint appears in the read only after a
  few seconds, so an immediate read can report the old value without the write having failed.
  Treating it as confirmation would be wrong; no change was made.
- **Double setup read:** confirmed by code and by Home Assistant core 2025.3 (§2). It is one complete
  read in the library constructor plus one in the first poll. Cost is one-time; correctness is
  unaffected. Skipping the second read would require changing `_connect`, identity checking and
  duty-cycle freshness for a one-time saving — rejected as a riskier change than the cost it removes.
- **Verification:** regression test `tests_ha/test_integration.py` counts one construction and two
  reads after setup, plus one more after a refresh. The note about local HA tests only applied to
  the plain unit-test environment; with HA installed locally (2026.10.4) all `tests_ha` tests run.
  CI runs `tests_ha` against HA 2025.3 and 2026.2.

## 9. Closed: stale-cache no-change guards (2026-11-25)

- **Live observation:** after a `climate.set_temperature` the new target became visible in HA only
  at the next 60 s poll. A second, different request sent inside that window could be dropped by the
  no-change guard: it compared the request with the last poll's snapshot, which still held the old
  value. The same applied to `_set_mode` after a setpoint had sent `MANUAL` in the combined telegram.
- **Fix:** the thermostat remembers the last sent temperature and mode until a coordinator update
  replaces the snapshot. Both the temperature and the mode guard compare against that pending value
  first; the snapshot is only used when nothing is pending. The pending temperature is also used for
  the reported target, so the UI shows a setpoint immediately instead of waiting for the poll.
- **Radio cost:** unchanged for normal use. Repeating an identical request is still suppressed, and
  no extra telegram is sent unless the caller actually asks for a different value.
- **Verification:** two regression tests in `tests_ha/test_climate_temperature.py` mock
  `async_request_refresh` to simulate the missing poll; both failed before the fix and pass after it.

## 10. Observability and quality gates (2026-11-27)

- **Telegram correlation (P1-1):** `telegram_log.py` records sent telegrams and correlates them with
  `L:` answers and the Cube's `S:` status. The documented wire format is
  `S:<duty hex>,<result>,<free slots hex>`; `result = 1` means the Cube discarded a command and
  logs a warning. Duty cycle, free slots, locally pending/rejected counts appear on the diagnostic
  sensors and in the redacted diagnostics download. The protocol has no queue-length field, so
  the misleading "Queued telegrams" sensor was removed in 1.9.1. This is observation only: the
  cause of the live setpoint cross-talk is still unknown, so **wait at least 60 s between room
  changes**.
- **Actions (P1-3):** integration-wide actions are registered from `services.py` via
  `async_setup_services`, with `CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)`.
  `get_schedule`/`set_schedule` use the official entity-service helper on HA 2025.10+ and the
  platform route on the declared 2025.3 minimum, so no action is registered twice. Reboot is an
  admin action and uses the serial read from the Cube, never a user-supplied address.
- **Gates (P1-4):** the combined run still requires 95 % overall; `scripts/check_coverage.py`
  applies the floor per module (two socket-hardware modules are listed as exempt in the script).
  `mypy --strict --follow-imports=skip` runs on the pure-logic modules in CI. Diagnostics are
  checked key by key in `tests_ha/test_diagnostics.py`, and `tests/test_release_consistency.py`
  checks manifest/changelog version, DE/EN links and translation parity.
- **Test framework (P2-1):** `pytest-homeassistant` replaces the broken
  `pytest-homeassistant-custom-component`; the pinned HA-2025.3 job was permanently red and now
  guards pure logic on the oldest supported Python instead.
- **Parser and reconnect (P2-3/P2-4):** `M:` index/total is validated, only a complete message
  replaces the remembered configuration, and `L:` entries stay inside their length byte. A failed
  connection is slowed down with capped backoff and recorded in diagnostics.
- **Async client (P2-2):** `async_client.py` is a typed asyncio building block with line framing,
  timeouts, serialisation and a cancellation-safe lock; it has strict-mypy and unit coverage but
  is **not yet wired into the coordinator**. `async-dependency` therefore remains `todo`.
- **Runbook (P2-5):** `RUNBOOK.md` documents the `C:`↔`M:` comparison and the 60 s rule. The
  `0x22` correction was observed once; its stability is unverified.

## 11. Control behaviour: room coupling, cross-talk and read-back delay (measured 2026-12-04)

Method: bench test on 2026-12-04 in the office and the living room. Each command was reset to its
starting value afterwards, and the final state was checked. Values come from the Cube's regular poll
and the integration's entities.

- **Room coupling confirmed (high confidence, repeated):** the office radiator thermostat and the office
  wall thermostat follow each other's setpoint after 1 to 3 min. The living-room thermostats (WZ left,
  WZ right) and the living-room wall thermostat follow each other in the same way.
- **Cross-talk across room boundaries (medium confidence; three cases, one series, both directions):**
  an office command of 19 → 19.5 °C moved the bedroom thermostat from 19 to 19.5 °C after about 2 min;
  after the reset it returned to 19 °C. A living-room command (WZ left) of 21 → 21.5 °C moved the office
  thermostat to 21.5 °C after about 3 min; after the reset it returned to 21 °C. The office wall
  thermostat kept its setpoint in both cases.
- **Actual temperature lags a setpoint command (high confidence, repeated):** after a setpoint command the
  radiator thermostats first report no actual temperature (null) and deliver a value only 1 to 3 min
  later. The wall thermostat and the children's-room thermostat report an actual temperature without any
  command. This confirms the existing documentation in section 4 and the protocol specification.
- **HYPOTHESIS (refuted for the current state, section 12):** the cross-talk was thought to come from
  inconsistent room codes between the Cube's `C:` configuration and its `M:` room list (see section 5,
  2026-11-25). The check of 2026-12-04 found no mismatch, so this is not the cause today. The integration
  does not expose the room assignment as an attribute, so this cannot be checked from Home Assistant.

- **Addressing flag (candidate fix, medium confidence):** up to 1.9.7 the set-temperature command used RF
  flag `04`. On 2026-12-04 that flag moved thermostats of other rooms in several attempts (2 to 4 min
  later), which fits a room group command. The command now uses flag `00`, which addresses the single
  device. The room ID and the mode bits stay in the value: `MANUAL` (1 << 6) must stay, because a test
  with mode 0 switched the device to automatic. Evidence is small: two commands with flag `00` (office to
  17 °C, bedroom to 19.5 °C). The Cube accepted both, each target took its value, and no other room changed
  its setpoint within 6 min after reconnection. This is a candidate, not a proven fix; a longer series is
  needed before the cross-talk counts as solved.

Practical consequence: keep the 60 s rule between room changes, and expect up to about 3 min before a
setpoint or actual temperature is confirmed in Home Assistant.

## 12. Room-code check: `C:` against `M:` (2026-12-04)

Method: read-only, one short connection to the Cube (`<cube-ip>`, TCP 62910). The Cube sends its state
on connect (`H:`, `M:`, one `C:` per device, `L:`); the check sent no commands. Byte 5 of each device's
decoded `C:` payload (room code) was compared with the room IDs in the `M:` list. The connection was
closed, and at least 30 s passed before any further connection. The byte offset is taken from the
check's own script; the protocol specification does not yet document it.

Result: **0 mismatches for the 9 radiator and wall thermostats.** Every room code in `C:` matches a
room ID in `M:`.

- **Hypothesis H1 (room-code mismatch as the cause of cross-talk) is refuted for the state of
  2026-12-04.** The finding in section 5 (five of nine devices, 2026-11-25) is historical. It stays in
  the record, because the correction history matters, but it is not a current fact.
- **Cross-talk remains observed and its cause is open** (three cases on 2026-12-04, section 11).
  Explanations not yet tested: room membership on the device side that the protocol does not show,
  routing inside the Cube, or weekly-programme changes that happened at the same time. The `C:`/`M:`
  comparison cannot tell these apart.
- The method is reproducible and non-invasive. It is described step by step in `RUNBOOK.md`.

## 13. Link-status loss events (observed 2026-12-04 and 2026-12-05)

Observations from three runs, one event in each (no addresses or serial numbers are recorded here):

- In each event, all radiator thermostats lost their link status within one poll: the `initialized` bit
  went clear, and the raw flags read `0000`.
- The integration then showed the thermostats as not initialised. The Cube reported them in automatic
  mode with a setpoint of 0 °C.
- In the three runs the Cube then did not answer for between 7 and 42 minutes.
- The cause on the Cube side is unknown. No other explanation has been tested. The integration reads the
  bits as the layout in `linkstatus.py` describes them (`MAX-CUBE-PROTOCOL-SPECIFICATION.md`, section
  "Flags1/flags2").

Behaviour of the integration (since 1.9.10):

- **Detection** (`linkstatus.LinkLossWatch`): each poll is compared with the one before. An event starts
  when at least three devices lose `initialized` in the same poll, or when every device that sends flags
  reads `0000`. It logs one warning and shows the repair hint `link_status_lost`. The event ends when all
  of its devices report `initialized` again, and then the hint is removed.
- **No automatic action.** The integration writes no setpoint and sends no restart. Restoring setpoints
  automatically is a separate decision, not taken in this change.
- **Automatic mode.** The entity's target temperature is the setpoint of the weekly programme for the
  current time, not the Cube's 0 °C. Without a programme no target is shown. The attribute
  `scheduled_temperature` is unchanged.
- **Regression tests.** The fake Cube (`tests/fake_cube.py`) models flag `00` (one device, bytes 6 to 8)
  and flag `04` (room group, room ID in byte 9). `tests/test_fake_cube.py` checks that a single-device
  command leaves the other thermostats of its room unchanged, and that a group command reaches all
  thermostats of its room but none in another room. The manual mode bit (value = 2 × temperature + 64)
  is tested for several temperatures.

Open points:

- The cause on the Cube side. The warning and the repair hint make the next events countable.
- Whether the events recur, and how often. The hint is shown in Home Assistant, the warning in the log.
- Whether an automatic restore of the setpoints is worth doing. It is not, until the cause is known.

## 14. Identity checks for discovery and the reboot button (1.9.11)

- **Discovery candidates are verified.** Broadcast replies are not authenticated. Every candidate from the
  integration's scan or from DHCP connects once and must report the announced serial number. A mismatch
  aborts with `wrong_cube`; no answer aborts with `cannot_connect`. No entry is created for an unverified
  serial, and no confirmation form is shown. The rule has applied since 1.9.9 (issue #67, closed by #68);
  the tests in `tests_ha/test_identity.py` cover the unknown serial, the matching serial and the error path.
- **The reboot button needs a valid serial number.** The reboot datagram carries the serial number, so the
  button is created only when the Cube reports one that passes `discovery.is_valid_serial`. Otherwise no
  button is created (`tests_ha/test_integration.py`).

## 15. Remembered rooms and devices when the Cube sends no M line (1.9.11)

- Every connection starts with an `H:` line. If that batch has no `M:` line, the integration applies the
  remembered M configuration (`last_m_message`) before it reads `C:` and `L:`. Before this, the remembered
  configuration was used only when an `M:` line was present but empty or unreadable, so a Cube that sent no
  `M:` line at all showed no devices.
- The check runs once per connection. A persistent connection sends only `L:` on each poll, so the device
  list is not rebuilt during normal operation. `m_message_missing` is set as it is for an empty line.
- Regression tests in `tests/test_m_message.py`: a connection without an M line restores the remembered
  devices, and polls without an M line on a persistent connection leave the device list unchanged. Both use
  a synthetic Cube, no hardware.

## 16. Programme retry and empty `L` answers during a link-status event (1.9.12)

- **Gate on the retry.** The one automatic resend of a programme that the Cube still shows as old (see
  `coordinator._async_verify_schedule`) is skipped while a Cube event of lost link status is active (section
  13), and when the last poll failed. The skip is logged at debug level and gives no warning. Manual commands,
  including frost protection, are not gated. Outside an event the resend is unchanged.
- **Counter for empty `L` answers.** An `L:` message that carries no device entry increments
  `empty_l_messages`, and `last_empty_l_at` records when the last one came. The diagnostics show both under
  `cube`. Undecodable input is not counted. The counter only observes; processing is unchanged.
- **Limits of the observation.** Empty answers shortly before link events were seen in a small sample, after
  the fact. This is not yet confirmed as a precursor. The counter is there to test it on more events.
- Regression tests: `tests/test_linkstatus.py` (counter), `tests_ha/test_integration.py` (gate during an event
  and after a failed poll; the normal resend is covered by the existing test), `tests_ha/test_diagnostics.py`
  (counter in the report).

## 17. Verification of the empty `M:` finding (18.12.2026, release 1.9.13)

- **Fact (hardware):** A read-only probe of the physical Cube on TCP 62910 showed the initial sequence `H:`,
  bare `M:`, `C:`, `L:` (empty). No configuration, reboot or reset command was sent; `q:` closed the session.
- **Fact (upstream):** The manufacturer client ignores `M:` lines without three arguments
  (`CubeConnection.java:172-180`). This integration already handles the case: an empty, short or unreadable
  `M:` line, and a connection with no `M:` line at all, fall back to the last readable M configuration.
  That configuration is also persisted across Home Assistant restarts
  (`coordinator._remember_m_message`, `Store`, `cube.parse_m_message`).
- **Fact (verification):** `pytest -q tests` on Windows with `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` (the Home
  Assistant pytest plugin cannot load on Windows because `fcntl` is missing): 249 passed, 2 xfailed.
  `tests/test_m_message.py` covers bare `M:`, a missing `M:` line, an unreadable payload, a broken remembered
  message and persistent polls. All test data is synthetic.
- **Inference:** No code change is needed in this repository for the observed hardware behaviour. The
  companion app applies the same idea from its SQLite cache.
- **Unknown / risk:** Whether the Cube lost its configuration permanently or only omits metadata in this
  session is unknown. A genuinely deleted room would be restored from the remembered message until a
  complete `M:` replaces it.
- **Live readback (18.12.2026):** HACS reports `installed_version=v1.9.13`, `available_version=v1.9.13`,
  no pending upgrade. The integration config entry is `loaded`. `maxcube_local.reconnect` succeeded and no
  new Cube timeout appeared after one poll interval. A repeat read-only TCP probe still returned
  `complete=True`, `metadataBlocks=0`, `rooms=0`, `devices=0` with firmware 275. This is a persistent
  Cube-side missing-M configuration, not a HACS or parser failure. Re-pairing through the MAX! software
  is the first complete recovery action; the integration cannot recreate paired devices.

<details>
<summary>Deutsche Fassung</summary>

- **Fakt (Hardware):** Eine rein lesende Sonde am physischen Cube auf TCP 62910 zeigte die Initialfolge
  `H:`, `M:` (leer), `C:`, `L:` (leer). Es wurden keine Konfigurations-, Reboot- oder Reset-Befehle
  gesendet; `q:` schloss die Sitzung.
- **Fakt (Hersteller):** Der Herstellerclient ignoriert `M:`-Zeilen ohne drei Argumente
  (`CubeConnection.java:172-180`). Diese Integration behandelt den Fall bereits: eine leere, kurze oder
  unlesbare `M:`-Zeile sowie eine Verbindung ganz ohne `M:`-Zeile greifen auf die letzte lesbare
  M-Konfiguration zurück. Sie wird über Neustarts von Home Assistant hinweg gespeichert
  (`coordinator._remember_m_message`, `Store`, `cube.parse_m_message`).
- **Fakt (Verifikation):** `pytest -q tests` unter Windows mit `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` (das
  Home-Assistant-Plugin kann auf Windows wegen fehlendem `fcntl` nicht geladen werden): 249 bestanden,
  2 erwartungsgemäß fehlgeschlagen. `tests/test_m_message.py` deckt `M:`, fehlende `M:`-Zeile,
  unlesbare Nutzlast, beschädigte gemerkte Nachricht und dauerhafte Abrufe ab. Alle Testdaten sind
  synthetisch.
- **Inferenz:** Für das beobachtete Hardwareverhalten ist in diesem Repository keine Codeänderung nötig.
  Die Begleit-App wendet dasselbe Prinzip aus ihrem SQLite-Cache an.
- **Unbekannt / Risiko:** Ob der Cube seine Konfiguration dauerhaft verloren hat oder in dieser Sitzung
  nur keine Metadaten sendet, ist unbekannt. Ein tatsächlich gelöschter Raum würde aus der gemerkten
  Nachricht wiederhergestellt, bis eine vollständige `M:`-Zeile ihn ersetzt.

</details>

## 18. Releasegremium 1.9.13 (18.12.2026)

- **Integrationtechnik: APPROVE.** No runtime protocol change is needed: the existing `last_m_message`,
  `parse_m_message` and coordinator persistence already restore the remembered layout for bare or missing
  M lines. The 1.9.13 package updates manifest, bilingual changelog and verification documentation.
- **Live-/HAOS-Reife: APPROVE with local evidence.** The physical Cube was checked read-only and the
  bare-M behavior is covered by 249 passing Pure tests plus 2 xfailed. A live 1.9.13 HACS installation
  is not claimed; this release contains no additional runtime code change.
- **Security-/API-Reife: APPROVE.** No credentials, network writes, pairing or reset commands are added;
  the persisted M payload remains local and redacted diagnostics are unchanged.
- **Overall: APPROVE.** Issue 78's missing-M failure is already addressed in 1.9.11 and remains protected
  by the 1.9.13 release metadata, documentation and tests. The residual is a genuinely lost Cube layout,
  which requires re-pairing and cannot be recreated by the integration.

## 19. C/L recovery fallback 1.9.14 (18.12.2026)

- **Fact:** A valid M configuration remains Source of Truth. When M is empty, unreadable or missing, C and L
  entries can now synthesize conservative device objects, preserve live values and keep known room/type hints.
  A complete M message replaces generic names and remains authoritative.
- **Fact:** Live readback showed no M blocks and no L entries in repeated read-only probes. C/L fallback can
  recover devices only if C/L still carry addresses and status; it cannot recreate a Cube that no longer
  reports them.
- **Integration:** Generic fallback devices are not a replacement for M pairing. Registry cleanup stays gated
  until a complete, stable M list arrives.
- **Security:** No reset, pairing, delete or metadata write is introduced. No private address or serial is
  written to docs or diagnostics.
- **Release gate:** 1.9.14 requires full unit/HA tests, HACS/Hassfest/CodeQL, the same live readback and
  a release gremium. A live hardware re-pair remains open until the Cube sends a complete M list.

## 20. Semantic M validation and frame-order fix (19.12.2026)

- **Fact:** A valid Base64 payload is not enough to confirm a complete M configuration. A payload that decodes
  to zero rooms or zero devices is semantically empty and now keeps `m_message_missing=True`.
- **Fact:** M is evaluated before C/L in a batched connection response, regardless of the Cube frame order.
  A C-before-M batch can therefore create C fallback devices from the already received hints. M is not dispatched twice after this pre-evaluation.
- **Name cache:** Complete M names are cached by serial number. If M/C/L fallback is used later, the cached or user-selected name is restored instead of an RF-address-only name. Explicit Home Assistant user names take precedence. Live verification restored the original names for the nine configured thermostats and wall thermostats by serial/RF-address mapping; public documentation does not reproduce serial numbers or private names.
- **Cache:** A semantically invalid persisted M payload is not kept as remembered metadata; the coordinator clears it and lets a later complete M payload replace it.
- **Verification:** 259 pure tests passed with 2 xfailed, 168 real-Home-Assistant integration tests passed,
  Ruff passed, and a live HAOS reconnect after Core restart kept 9 MAX! climate entities available.

## 22. Live M/C/L fix 1.9.17 (2027-01-01)

- **Root cause:** The M semantic validator required `pos == len(data)`. Real V2 payloads append one daylight-saving byte after the complete room/device entries. The validator therefore marked complete live M layouts missing and created only C/L fallback entities.
- **Fix:** Accept exactly one trailing daylight-saving byte for V2 payloads; reject extra trailing bytes and maintain exact validation for V1 layouts.
- **Regression:** Synthetic V2 payload and parser tests cover the trailing byte and extra-tail rejection. The complete M suite passed.
- **Live proof:** A live `MaxCubeWithStatus` connection returned `m_message_missing=False`, 536 Base64 M characters, 6 rooms and 9 devices.
- **User effect:** The missing-device-list repair hint clears after a valid M/C/L poll instead of remaining after a complete live M response.

## 21. Release-gate status 1.9.14–1.9.16 (reviewed 2026-12-20)

- **Published state (read-only GitHub readback 2026-12-20):** `main` and the release tag are `v1.9.16` (19.12.); the manifest declares `1.9.16`. The changelog documents the test evidence for 1.9.14, 1.9.15 and 1.9.16 (latest: 259 pure tests passed with 2 xfailed, 168 Home Assistant integration tests passed, Ruff and Mypy green).
- **Live/HAOS evidence:** the dated HACS/entry readback of 18.12. applies to `v1.9.13`. No fresh dated readback for `v1.9.14`, `v1.9.15` or `v1.9.16` is available here. Status: `unverified` for those three versions — not green, not a regression claim.
- **Gremium:** a four-perspective entry exists for 1.9.13 and the 1.9.14 draft. No entry was found for 1.9.15 or 1.9.16. Missing review is not approval.
- **Integration technology:** `quality_scale: gold`; Platinum rules (`async-dependency`, `strict-typing`) remain documented as open. No runtime change is made by this section.
- **Security/API:** no credentials or cloud account; diagnostics redact identifiers and hash telegrams. `.gitignore` was extended on 2026-12-20 with secret patterns (`.env`, `*.pem`, `*.key`, `secrets.*`) as a preventive measure; nothing was removed or rotated. The MAX! protocol itself remains unauthenticated.
- **Release recommendation:** hold any new tag/release until a dated live readback and a four-perspective gremium entry exist for the candidate. Existing published releases are not questioned; no rollback need is evidenced.
- **Hardware item:** issue #78 (missing complete `M:` structure) was closed on 2026-12-22 (GitHub readback 2027-01-01). C/L fallback and the serial-name cache remain conservative; they do not recreate lost pairing data. A new public comment requires explicit approval.

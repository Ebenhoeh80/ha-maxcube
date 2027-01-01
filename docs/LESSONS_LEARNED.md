# Lessons Learned — ha-maxcube

**Status:** 2027-01-01 · `locally tested` / `live verified` separated from `inference`

This document captures engineering lessons that prevent false device state, unsafe writes, overlapping Cube connections or misleading public claims. It complements `API.md`, `ENGINEERING.md`, `RUNBOOK.md` and `CHANGELOG.md`.

## Evidence convention

- `locally tested`: reproduced in pure/unit or real-Home-Assistant tests.
- `live verified`: reproduced against real Cube/HAOS hardware.
- `inference`: derived from source or protocol structure without live proof.
- `unknown`: not established and must not be reported as fact.

## 1. The Cube is single-client, not a standing server

**Lesson:** A standing connection would be faster but blocks the MAX! app and delays duty-cycle/fresh-state collection.

**Implementation:** polls open and close short TCP connections; all I/O is serialized in a dedicated worker. A second connection waits rather than overlapping.

**Regression:** cancellation, overlap, refused/reset and shutdown tests.

**Evidence:** `live verified` one-poll timing and single-client behavior; `locally tested` serialization.

## 2. Async cancellation may still leave worker I/O running

**Lesson:** An `asyncio.Lock` released by cancellation while executor I/O is still active can allow overlap.

**Implementation:** Cube calls use a thread worker and entry-level command serialization. The worker serializes snapshots and I/O, while independent refresh locks coordinate schedules.

**Regression:** cancellation race tests and next-call blocking tests.

**Evidence:** `locally tested`.

## 3. Read-back is refresh, not acknowledgement

**Lesson:** The target can remain stale for several seconds after a radio command.

**Implementation:** read-back refreshes Home Assistant state only. It does not compare requested and read values or raise on mismatch.

**Regression:** stale climate snapshot and pending-value tests.

**Evidence:** `live verified` setpoint lag on a real Cube; immediate old-value read is expected behavior.

## 4. Missing M is different from missing C/L

**Lesson:** Empty or semantically invalid M payloads must not wipe the known device layout or be treated as a complete registry snapshot.

**Implementation:** complete M is evaluated before C/L. Semantically empty M sets `m_message_missing`; complete M rebuilds; C/L create conservative fallback devices only; registry cleanup remains gated.

**Regression:** bare M, empty M, fragmented M, C-before-M, empty L and stable-list cleanup tests.

**Evidence:** `locally tested`; historical live M/L loss belongs to hardware diagnostics, not a software fix.

## 5. C/L fallback does not recreate pairing

**Lesson:** Generic C/L fallback can preserve observability, but it cannot reconstruct lost pairing metadata or room/link configuration.

**Implementation:** fallback names and room hints are conservative. Three stable complete-M polls are required before stale registry cleanup resumes.

**Regression:** missing-M, C/L fallback, name cache and registry cleanup tests.

**Evidence:** `locally tested`; physical re-pair remains `unknown`/outside the integration.

## 6. Serial and RF names are identity boundaries

**Lesson:** RF addresses are transport identifiers, not stable public names or proof of Cube identity.

**Implementation:** Cube identity is based on a validated serial. Complete M names are serial-keyed. Explicit Home Assistant user names take precedence.

**Regression:** migration, identity change, address change and name override tests.

**Evidence:** `locally tested` and historical live name restoration.

## 7. The 15-minute battery hold reduces flapping, not uncertainty

**Lesson:** Battery flags can disappear and reappear over minutes or hours while the Cube is resynchronizing.

**Implementation:** low-battery state is held for 15 minutes after the last report. The integration does not interpret intermittent Cube flags as a final battery replacement diagnosis.

**Regression:** battery hold tests.

**Evidence:** `live verified` fluctuation cases historically observed; persistent Cube setup state remains the Cube's responsibility.

## 8. Weekly schedules require 0.5 °C and 24:00 rules

**Lesson:** The library schedule encoder loses/does not safely express all required values; period and day validation must be explicit.

**Implementation:** `schedule.py` validates and encodes 0.5 °C periods, 24:00 end and changed days. Services support by-day and copy operations.

**Regression:** schedule parse/encode, changed-day, duplicate, invalid-time and copy tests.

**Evidence:** `locally tested`; live write acceptance for 8–13 points remains `unknown`.

## 9. 8–13 switch points are intentionally not silently enabled

**Lesson:** The original app can send a second 7+6 telegram, but the Cube's acceptance of that second telegram is not verified.

**Implementation:** writing 8–13 points is refused; documentation does not claim hardware support.

**Regression:** schedule limits and 7-point maximum tests.

**Evidence:** `locally tested`; live 7+6 acceptance `unknown`.

## 10. Radio writes have to be separated from stale state

**Lesson:** A stale Home Assistant snapshot can suppress or duplicate changes if pending state is not tracked.

**Implementation:** climate entities track pending temperature/mode until a coordinator snapshot replaces it. Identical requests are suppressed; duty-cycle writes are refused at the safe limit.

**Regression:** stale snapshot, pending mode/temperature and duty-cycle tests.

**Evidence:** `locally tested` and live radio-budget observations.

## 11. Schedule-card partial failure needs per-target status

**Lesson:** Copying or writing several targets can leave all affected targets marked changed even after one succeeds.

**Implementation:** days remain marked on partial failure; no silent success is reported.

**Evidence:** `locally tested`; per-target UI status remains an open product improvement.

## 12. Diagnostics must never become a private-payload dump

**Lesson:** Raw frames and identifiers are unsuitable for public issues and support exports.

**Implementation:** diagnostics redact host, serial, names, RF address and private titles. Telegram observations contain counts/status/redacted correlation values, not raw payload data.

**Regression:** redaction and diagnostics schema tests.

**Evidence:** `locally tested`.

## 13. A test-stack bump is not a single-package bump

**Lesson:** HA and pytest-homeassistant pin matching core/plugin packages; habluetooth and plugin fixtures are coupled.

**Implementation:** `requirements_test.txt` pins HA and pytest-homeassistant together and habluetooth to the matching fixture-compatible version. Dependabot updates are grouped.

**Regression:** clean WSL Python 3.14 venv, CI HA tests, Ruff and Mypy.

**Evidence:** `locally tested` and live GitHub CI; `habluetooth 9.0.0` in isolation was rejected after `ha-tests` failure.

## 14. httpx/respx plugin separation belongs in the test command

**Lesson:** Running pure and HA suites in one pytest process can import `httpx` before HA's `httpx2.alias_httpx()` and fail at plugin load.

**Implementation:** the CI and local verification run HA tests, then pure tests with `-p no:respx -p no:cacheprovider` in separate processes.

**Regression:** combined coverage and pure-suite commands.

**Evidence:** `locally tested` in WSL Python 3.14.

## 15. M/C/L fallback must not change the hardware claim

**Lesson:** A software fallback is not evidence that the Cube has recovered pairing or radio registration.

**Implementation:** fallback entities can remain visible for observability; real `L:` telemetry and complete M metadata are required for live write/recovery claims.

**Evidence:** `live verified` repeated empty `L:` and `l:` after Cube restart/battery replacement.

## 16. Public issue closure needs a live post-readback

**Lesson:** Closing an issue or merging a fix is not complete until branch, PR and text/head/status are read back from the live remote.

**Implementation:** public PR/issue actions include live checks and post-readback. Issue #78 was closed after the implementation and GitHub readback, not from source evidence alone.

**Evidence:** GitHub readback and CI results.

## 17. Quality Scale is a contract, not a label

**Lesson:** Gold Scale does not remove open protocol or live-evidence issues, and does not imply Platinum.

**Implementation:** Platinum open items remain `async-dependency` and `strict-typing`. Release gates require integration, live/HAOS, security/API and overall-risk perspectives.

**Evidence:** manifest and quality-scale files plus CI/HACS/Hassfest evidence.

## 18. V2 M payloads may have a final daylight-saving byte (2027-01-01)

**Lesson:** A payload can be structurally complete and still differ from `len(data)` by exactly one V2 daylight-saving byte.

**Fix:** Accept `pos == len(data)` or `pos + 1 == len(data)` only for V2 magic/version and only one supported terminal property. Reject two or more trailing bytes.

**Regression:** Parser and rebuild tests pass; live proof returned 6 rooms/9 devices and cleared `m_message_missing`.

**Evidence:** `LIVE VERIFIED` against the real Cube on 2027-01-01; no hardware write was used.

## Open decisions

- True async Cube dependency and strict typing Platinum compliance.
- Live pairing/inclusion product flow.
- 7+6 weekly schedule acceptance and read-back.
- 8..13 switch-point write semantics.
- Cause and recovery of cross-room setpoint behavior.
- Duty-cycle threshold and stale/empty `L:` hardware semantics.
- Long-term link-loss and battery-error recovery.

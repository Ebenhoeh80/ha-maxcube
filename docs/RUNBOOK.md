# Runbook: room assignment and radio commands (MAX! Cube)

This is an **operating guide**, not a code fix. It documents how to read the
Cube's answers when a command appears to reach the wrong room. It changes
nothing on the hardware by itself.

## Before changing several rooms

Wait **at least 60 seconds** between commands that change different rooms.
Six room changes 15 seconds apart were observed to cross-talk on one system;
a single change did not. The cause is still unknown, so this is an operating
rule and not a claimed fix. The integration does not queue or resend commands —
the Cube owns its queue.

## Observe before theorising

1. Download **Diagnostics** for the integration entry (⋮ → Download diagnostics).
2. Look at `cube.queue_status`, `cube.pending_telegrams`,
   `cube.rejected_commands` and `telegram_observation`. The Cube's `S:` answer is
   `S:<duty hex>,<result>,<free slots hex>`; it has **no** queue-length field.
   - `queue_status.status = 1`: the Cube **discarded** a command. The integration
     logs a warning in this case.
   - `queue_status.duty_cycle = 100`: the radio budget is exhausted; commands
     are refused.
   - `queue_status.free_memory_slots`: free slots reported by the Cube.
   - `pending_telegrams`: telegrams sent by Home Assistant that have not yet
     been acknowledged by an `L:` answer. This is **not** a Cube queue count
     and **not** proof that a setting arrived at a thermostat.
    - `m_message_missing = true` (internal) or several polls without a readable
      `M:`: automatic registry cleanup is on hold (see below).
3. Only then decide whether this was a rejected command, a busy radio or a
   wrong room.

## Untrustworthy device list: automatic cleanup paused

An incomplete `M:` fragment, an empty or an unreadable message sets the internal `m_message_missing` flag. From 1.9.14, C/L addresses can create conservative fallback devices only when C or L is still received; if C/L are empty too, no device list can be reconstructed. Since 1.9.2 the automatic registry cleanup therefore waits for a trustworthy device list: while the flag is set, no device is removed from Home Assistant automatically. A device the Cube really no longer reports can still be deleted manually (**Settings → Devices & Services → select the device → ⋮ → Delete**). After three consecutive complete `M:` polls with the same device list the integration again removes devices the Cube no longer reports. Since 1.9.4, complete `M:` messages rebuild the device list instead of accumulating devices; fragments do not mutate the list and existing live objects keep their `L:` values.

The repair hint *MAX! Cube sends no device list* appears after three polls without a readable `M:` and clears with the next complete `M:`. The diagnostics download shows `cube.m_message_missing` (current state), `polls.m_missing_polls` (consecutive polls without a readable `M:`) and `polls.m_stable_polls` (consecutive complete polls with the same device list, capped at 3).

**The cause of the case reported in discussion #53 is still not established.** Pausing cleanup only prevents a partially read list from deleting thermostats that are still paired; it does not explain the reported case.

## Compare `C:` with `M:` after a restart or programme change

Each thermostat keeps its own room code in its `C:` answer; the Cube lists the
rooms in the `M:` answer. These are two different sources. A deviation was
observed on five of nine devices on one system (2026-11-25); a correction with `0x22` worked
there, but its stability after a Cube restart or weekly-programme change is
**not verified**. The check of 2026-12-04 on the same system found **no** mismatch (0 of 9).

Method (read-only, no commands sent):

1. Open **one** short connection to the Cube (`<cube-ip>`, TCP port 62910). Read only what the Cube
   sends on connect: `H:`, `M:` and one `C:` per device. Do not send anything.
2. Close the connection. Wait **at least 30 seconds** before any further connection, because the Cube
   accepts a single client and the MAX! app needs it too.
3. For each device, decode its `C:` payload and read **byte 5** (room code). Compare it with the room
   IDs in the `M:` list. Record the device by a placeholder such as `<serial>` in any shared note.
4. Any mismatch is a finding to verify, not yet a cause. Only then, if needed, correct the device with
   the MAX! software and repeat the comparison. Do not treat the correction as permanently verified.
5. Do **not** change the addressing because of a mismatch alone. Setpoint commands address the single
   device (flag `00`). The earlier group flag `04` moved thermostats of other rooms; see
   `ENGINEERING.md`, section 11.

Repeat the check after a Cube restart or a weekly-programme write. Never publish device IDs,
RF addresses, IP addresses or serial numbers in issues or pull requests.

The integration reads room IDs from `M:` and does **not** write `C:` codes.
Factory reset (`a:`) is intentionally not offered.

## Link-status loss: several thermostats at once

Rarely, the Cube reports the link status of all its radio thermostats as lost in the same poll. The
integration then logs one warning and shows the repair hint *MAX! Cube lost the link status of several
thermostats*. The cause is in the Cube and is not known yet; the integration does not fix it and does not
change any setpoint. The observations are in `ENGINEERING.md`, section 13.

What to do:

1. Check every thermostat by hand, on the device or in the MAX! software: display, valve and setpoint. In
   the observed cases the Cube reported the thermostats in automatic mode with a setpoint of 0 °C.
2. Set the setpoints again where needed. The integration does not restore them.
3. Wait for the hint to go away. It clears by itself once all devices report their link status again.
4. If the Cube stays silent for more than 30 minutes, restart it at the device: disconnect its power
   supply for 10 seconds. The integration does not restart the Cube.
5. For a support case, note the time of the warning and the diagnostics download. No addresses or
   serial numbers are needed.

## What stays open

- The root cause of setpoint deviations after a Home Assistant restart and of the case reported in discussion #53; deferring registry cleanup since 1.9.2 is a safeguard, not an established cause.
- No open actual-temperature parser edge: radiator thermostats report the 9-bit value only when the Cube includes it in the `L:` frame (often after valve/setpoint activity); zero means missing or not supplied. The integration does not infer or invent a temperature.
- Port 62910 refusing connections after a pairing/metadata session (ping and
  UDP discovery still work). The integration records failed attempts with
  backoff in diagnostics; it does not claim a fix.
- The exact duty-cycle limit and the stability of the `0x22` correction.
- The meaning of the second of the 13 weekly-programme slots ("7 + 6").

None of these are asserted as solved. See `ENGINEERING.md` for the known limits.

## Live M/C/L recovery procedure (v1.9.14)

1. Keep one Cube TCP client at a time. Do not run HA polling and the MAX! app in parallel during pairing or metadata recovery.
2. Restore the remembered M layout only with the serial-bound companion app cache; do not write metadata into an unknown or mismatched Cube.
3. Open inclusion windows in the MAX! software when a device must be paired again. A found device is a live N: result, not an assumption about the whole list.
4. After pairing, wait at least 60 s, then read the complete H/M/C/L state once. A successful recovery requires a readable M list or a usable C/L fallback plus HA climate entities.
5. Accept target temperature, schedule and valve values only from the Cube's snapshot. A missing 9-bit radiator actual temperature remains unknown; never substitute a guessed value.
6. Verify at least two consecutive polls. If the Cube times out or M becomes unreadable, preserve the remembered list and pause automatic registry cleanup.
7. v1.9.14 may be installed by HACS only after the HACS repository cache has refreshed the release.

# Release Gate 1.9.17

**Status:** 2027-01-01 · `LIVE VERIFIED` for M/C/L recovery

## Recommendation

**APPROVE for release 1.9.17**, subject to final CI and live post-readback.

## Four perspectives

### Integration technology

- A complete V2 M payload may include one trailing daylight-saving byte.
- The semantic validator now accepts exactly this one-byte property and rejects two or more trailing bytes.
- C/L fallback and cache fallback remain unchanged.
- A complete M payload clears `m_message_missing`, rebuilds rooms/devices and allows the repair hint to clear.

### Live/HAOS readiness

- Real Cube/TCP live proof: 6 rooms and 9 devices rebuilt by `MaxCubeWithStatus`.
- `m_message_missing=False`, complete M cache length 536 Base64 characters.
- A separate 31-test parser/M suite passed.
- Full suite gate: 260 pure tests passed, 2 xfailed, 95.30% coverage.

### Security/API readiness

- No reset, deletion, firmware or metadata write was performed.
- No private serial, RF address or room/device name is published in this gate.
- The fix is parser-only and affects no credentials or authentication.
- Existing unauthenticated MAX! protocol LAN/VLAN limitation remains documented.

### Overall

- Benefit: removes false missing-device-list hint when the Cube sends a complete V2 M payload.
- Risk: low/medium; strict trailing-byte validation prevents overacceptance.
- Reversibility: branch/PR and patch release rollback are standard and reversible.
- No functionality is removed.

## Public post-readback

- **Tag/release:** `v1.9.17`, published 2027-01-01, not draft/prerelease.
- **Asset:** `maxcube_local.zip`, published with the HACS release workflow.
- **SHA-256:** `62f44b42c92177aa5dc6a745238449d837ea7096f3f4e00ce93b6a0b3a5575fc`; verified against the downloaded asset.
- **Live Cube proof:** `m_message_missing=False`, 536 M characters, 6 rooms and 9 devices.
- **HAOS action still required:** update/reload the integration entry once; the next valid M/C/L poll must remove the missing-device-list repair hint.

## Remaining items

- HAOS real integration entry post-readback after installing 1.9.17.
- 8–13 switch-point live acknowledgement.
- Full pairing/inclusion workflow live verification.
- Platinum `async-dependency` and `strict-typing` work.

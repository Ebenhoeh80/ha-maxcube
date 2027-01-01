# Release-Gate 1.9.17

**Stand:** 2027-01-01 · `LIVE VERIFIZIERT` für M/C/L-Wiederherstellung

## Empfehlung

**FREIGABE für Release 1.9.17** nach finalem CI- und Live-Post-Readback-Gate.

## Vier Perspektiven

### Integrationstechnik

- Ein vollständiges V2-M-Payload kann ein abschließendes Daylight-Saving-Byte enthalten.
- Der Semantikprüfer akzeptiert genau dieses Ein-Byte-Feld und lehnt zwei oder mehr Tail-Bytes ab.
- C/L-Fallback und Cache-Fallback bleiben unverändert.
- Ein vollständiges M-Payload löscht `m_message_missing`, baut Räume/Geräte neu auf und erlaubt das Verschwinden des Reparaturhinweises.

### Live-/HAOS-Reife

- Live-Cube-Proof: 6 Räume und 9 Geräte von `MaxCubeWithStatus` neu aufgebaut.
- `m_message_missing=False`, vollständiger M-Cache mit 536 Base64-Zeichen.
- Gezielte 31-Test-Suite für Parser/M grün.
- Gesamtes Gate: 260 Pure-Tests bestanden, 2 xfailed, 95,30 % Coverage.

### Security-/API-Reife

- Kein Reset, Lösch-, Firmware- oder Metadaten-Write ausgeführt.
- Keine privaten Seriennummern, Funkadressen oder Raum-/Gerätenamen veröffentlicht.
- Fix betrifft nur Parser/Semantik, keine Credentials oder Authentication.
- LAN-/VLAN-Grenze des unauthentifizierten MAX!-Protokolls bleibt dokumentiert.

### Gesamtschaubild

- Nutzen: Kein falscher Gerätelisten-Hinweis bei vollständigem V2-M-Payload.
- Risiko: niedrig/mittel; strikte Tail-Regel verhindert Überakzeptanz.
- Reversibilität: Branch/PR/Patch-Revert standardmäßig reversibel.
- Keine Funktion entfernt.

## Offene Punkte

- Live-HAOS-Entry-Post-Readback nach Installation 1.9.17.
- Live-Ack für 8–13 Schaltpunkte.
- Live-Pairing-/Inclusion-Ablauf.
- Platinum `async-dependency` und `strict-typing`.

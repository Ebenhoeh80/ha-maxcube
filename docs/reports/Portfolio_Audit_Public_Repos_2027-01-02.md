# Portfolio-Audit öffentlicher Projekte

Stand: 2027-01-02  
Methode: Vier-Perspektiven-Gremium (Integrationstechnik, Live-/HAOS-Reife, Security-/API-Reife, Gesamtbild).  
Scope: `welock-bluetooth`, `zendure_cloud`, `ha-maxcube`, `ha-tsun-inverter`, `xplat-maxcube`.  
Schreibstatus: Read-only. Kein Repository-Commit, kein Tag, kein Release, keine HACS-/HAOS-/Hardware-Schreibaktion ausgeführt.

## Executive Summary

| Rang | Projekt | Gesamt | Urteil | Kernbefund |
|---:|---|---:|---|---|
| 1 | `ha-maxcube` | 4.8/5 | GO | Stärkste lokale/Live-Protokollreife, 260 dokumentierte Pure-Tests, 95,30 % dokumentierte Coverage, 6 Räume/9 Geräte live belegt. |
| 2 | `zendure_cloud` | 4.5/5 | GO | HTTPS-only, HACS aufgenommen, Live-HAOS-Reife, 55/55 Entitäten und HEMS-Limits dokumentiert; Schreib-/Soak-Resten offen. |
| 3 | `xplat-maxcube` | 4.2/5 | CONDITIONAL | 640/640 lokale Tests, Live-Sollwert-/Readback-Nachweis, Cross-Platform; Windows-Codesignierung fehlt. |
| 4 | `welock-bluetooth` | 3.4/5 | CONDITIONAL | Aktive Hardware-/Modellarbeit, Fail-Closed-Sicherheit, fünf offene Hardware-Issues und ein Draft-Write-PR. |
| 5 | `ha-tsun-inverter` | 3.1/5 | CONDITIONAL | Read-only-Monitoring, 111 lokale Tests, Live-0.5.7-HAOS-Nachweis; 71 % Coverage, Bronze und HACS-Maintainer-Entscheidung offen. |

## Live-GitHub-Stand

| Projekt | main HEAD | Neueste stabile Release | Offene PRs | Offene Issues | Main-CI |
|---|---|---|---:|---:|---|
| `welock-bluetooth` | `42f6f52` | `v3.1.0`; RC `v3.3.0-rc.4` | 1 Draft | 5 | CI/Hassfest/HACS/CodeQL grün |
| `zendure_cloud` | `7ea69ad` | `v2.1.0` | 0 | 0 | Tests/Hassfest/HACS/CodeQL grün |
| `ha-maxcube` | `91edf18` | `v1.9.17` | 0 | 0 | Tests/Validate/CodeQL grün |
| `ha-tsun-inverter` | `e74c7f8` | `v0.5.7` | 0 | 0 | CI/Hassfest/HACS/CodeQL grün |
| `xplat-maxcube` | `089a126` | `v1.1.5` | 0 | 0 | CI/CodeQL grün |

Alle lokalen Hauptcheckouts sind am 2027-01-02 clean und `0/0` hinter/vor `origin/main`.

## Vier Perspektiven

### 1. Integrationstechnik

- **Keine P0-Blocker:** Architektur, Releases und CI sind aktuell konsistent.
- **P1:**
  - WeLock: RC-/Modellmatrix und BLE-Cloud-Handoff vor Hardwareanspruch absichern.
  - Zendure: exakten `v2.1.0`-HAOS-Shared-Device-Readback wiederholen.
  - HA-MAXCUBE: `v1.9.17`-Entry, Repair-Status und M/C/L-Readback live bestätigen.
  - TSUN: mehrere Cloud-Inverter sowie MQTT-Fallback/Heartbeat unter dem exakten `0.5.7`-Commit prüfen.
  - Xplat-MAXCUBE: 8–13-Schaltpunkte und Pairing live verifizieren.

### 2. Live-/HAOS-/Hardware-Reife

- **Stärkste Reife:** Zendure und TSUN haben dokumentierte HAOS/HACS-Post-Readbacks.
- **Stärkste lokale Hardwaretiefe:** HA-MAXCUBE und APP-MAXCUBE besitzen reversible Cube-I/O-Nachweise.
- **WeLock:** Hardware-/Modellbelege bleiben auf einzelne Modelle begrenzt; Unlock für unknown layouts bleibt fail-closed.
- **APP-MAXCUBE:** Live-Sollwert/Readback belegt, Codesignierung und Signing-Status bleiben offen.

### 3. Security-/API-Reife

Gesamtscore: **4/5**.

- Keine offenen P0-Secrets, Dependabot- oder Secret-Scanning-Funde gefunden.
- P1:
  - MAX!-LAN-Protokolle sind unauthentifiziert; VLAN/LAN-Trennung bleibt Pflicht.
  - HA-Konfigurationsspeicher/Backups können Zendure-Credentials oder TSUN-Credential-Äquivalente enthalten.
  - WeLock-Draft-PR `#76` darf vor Manufacturer-/Ack-/mechanischem Hardwarebeleg nicht gemergt oder als Release-Funktion dargestellt werden.
- P2:
  - WeLock: zwei offene CodeQL-Befunde in `tools/welock_re_kit.py`.
  - WeLock: lokale Unlock-Command-/Importdateien sind security-sensitive.
  - TSUN/Zendure: Cloud-Verträge bleiben teilweise unofficial bzw. ohne vollständige Schreib-/Refresh-Semantik.
  - Xplat: Serien-/Geräteinformationen in Diagnosedaten vor öffentlicher Weitergabe prüfen.

### 4. Gesamtbild

1. **HA-MAXCUBE — GO:** stärkste lokale System-/Parser-Reife; nächstes Ziel: dokumentierten HAOS-Post-Readback für 1.9.17 und Live-Pairing-/Profilgrenzen.
2. **Zendure — GO:** read-only, stabile HACS-/HAOS-Reife; nächstes Ziel: 24-h-Soak und unabhängigen App-/Field-Abgleich.
3. **APP-MAXCUBE — CONDITIONAL:** 640/640 Tests und Live-Sollwert-Readback; Windows-Codesignierung vor breiter 1.x-Empfehlung.
4. **WeLock — CONDITIONAL:** Community-/CI-Reife stark, Hardware-/Modellmatrix fragmentiert; Stable-Promotion erst nach Hardware-/Ack-/mechanischem Beleg.
5. **TSUN — CONDITIONAL:** Read-only-Cloud-/MQTT-Monitoring reif genug für Patch-Releases, aber kein 1.0-Nachweis breiter Modell-/Firmwarekompatibilität.

## Lokale Verifikation

- WeLock: Plain-Testlauf grün, 1 Live-Smoke-Test übersprungen, Ruff grün.
- Zendure: 126 Pure-Tests / 5 Subtests grün; dokumentierter Gesamtlauf 236/236 und 97 % Gesamtabdeckung.
- HA-MAXCUBE: HA-Core-Lauf in der vorhandenen WSL-Umgebung konnte wegen fehlendem `pytest_homeassistant` nicht starten; kein Projektfehler behauptet, stattdessen dokumentierter 260-Pure-Test-/95,30-%-Gate-Wert weitergeführt.
- TSUN: 111 Tests unter WSL grün; Ruff/Format/MyPy grün.
- APP-MAXCUBE: 640/640 Tests erfolgreich in 5 Testprojekten; Build grün.

## P0/P1/P2

### P0

Keine belastbaren P0-Funde. Keine eindeutige Datenverlust-, Secret- oder öffentlich kritische Produktionslücke gefunden.

### P1

1. WeLock: Draft-Write-/TimeSync-PR und unbekannte Modell-Layouts bis Hardware-/Mechanik-/ACK-Nachweis sperren.
2. MAX!-Projekte: LAN-Zugriff auf TCP/UDP segmentieren; keine Portweiterleitung oder untrusted LAN-Write-Gates.
3. Credential-Äquivalente in HA-Backups für Zendure/TSUN und Unlock-Command-Cache für WeLock als security-sensitive behandeln.
4. HACS-Post-Readbacks und Maintenance-Status für alle Releases dokumentieren.

### P2

1. Gemeinsames Evidenzschema für alle Projekte.
2. Gemeinsame MAX!-Protokoll-/Schaltpunkt-/Pairing-/Readback-Vektoren testen.
3. WeLock CodeQL-Befunde bereinigen.
4. TSUN Coverage und HACS-Maintainer-Status verbessern.
5. APP-MAXCUBE Windows-Codesignierung und Signatur-Smart-App-Control-Test ergänzen.

## Optimierter Wiederholungs-Prompt

```text
Handle als professionelles Softwarehaus und führen ein Vier-Perspektiven-Gremium:
Integrationstechnik, Live-/HAOS-Hardware-Reife, Security-/API-Reife und Gesamt-Schaubild.

Bewerte die öffentlichen Projekte:
- Ebenhoeh80/welock-bluetooth
- Ebenhoeh80/zendure_cloud
- Ebenhoeh80/ha-maxcube
- Ebenhoeh80/ha-tsun-inverter
- Ebenhoeh80/xplat-maxcube

Arbeite read-only, sofern kein Release oder Public Write ausdrücklich freigegeben ist.
Prüfe live: main HEAD, Releases/Tags, offene PRs/Issues, HACS-Status, CI, Security Alerts, lokale Dirty-/Ahead-/Behind-States.
Trenne: statisch belegt / lokal getestet / live verifiziert / unbelegt.
Fehleranalyse: VERIFIED / LIKELY / UNKNOWN / DISPROVEN.
Keine Secrets, privaten Identifikatoren, MACs, Seriennummern oder Unlock-/Credential-Payloads ausgeben.
Bewerte: Kompatibilität, Datenfluss, Wartbarkeit, Backward Compatibility, Regressionen, Live-/HAOS-Reife,
Rollback, Privacy, API-Vertrag, Write-Sicherheit, dokumentierten Hardware-Nachweis und Community-Reife.

Liefere:
1. Executive Summary und Rangliste.
2. Vier-Perspektiven-Tabelle mit Scores 1-5.
3. P0/P1/P2-Befunde.
4. GO/CONDITIONAL/HOLD je Projekt.
5. Test-/CI-/Security-/Release-Evidenz mit Datum und Quelle.
6. Je Projekt genau einen nächsten minimalen Readback oder Gegenbeleg.
7. Cross-Projekt-Actions und optimierte Release-Reihenfolge.

Keine Vermutung als Geräte-, Unlock-, Schreib- oder Live-Fakt darstellen.
Keine öffentlichen Kommentare, Merges, Tags oder Releases ohne gesonderte Freigabe.
```

## Ergebnis

Die Portfolio-Landschaft ist insgesamt **CONDITIONAL-GO**: Kein P0-Fund, aber weiterhin keine pauschale Freigabe für alle Hardware-/Write-/Modellecks. HA-MAXCUBE und Zendure sind am stärksten release-/live-verifiziert; Xplat und TSUN benötigen Folge- und Signatur-/HACS-Nachweise; WeLock bleibt durch Hardwaremodell-/Unlock-Semantik besonders sperrpflichtig.

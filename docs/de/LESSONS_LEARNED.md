# Lessons Learned — ha-maxcube

**Stand:** 2027-01-01 · `lokal getestet` / `live verifiziert` getrennt von `INFERENZ`

Dieses Dokument sammelt technische Erkenntnisse, die falschen Gerätezustand, unsichere Schreibaktionen, konkurrierende Cube-Sitzungen oder irreführende öffentliche Aussagen verhindern. Ergänzend gelten `API.md`, `ENGINEERING.md`, `RUNBOOK.md` und `CHANGELOG.md`.

## Evidenzkonvention

- `lokal getestet`: Unit-/Pure- oder echte Home-Assistant-Testumgebung.
- `live verifiziert`: reales Cube-/HAOS-Hardwareevidenz.
- `INFERENZ`: aus Quell- oder Protokollstruktur abgeleitet.
- `UNBEKANNT`: nicht nachgewiesen und nicht als Tatsache darzustellen.

## 1. Der Cube ist Single-Client

Eine Dauerverbindung wäre schneller, würde aber die MAX!-App sperren und Duty-Cycle-/Frischeinformationen verzögern. Polls öffnen kurz, lesen und schließen. Cube-I/O wird in einem Worker serialisiert. **Live verifiziert** für Timing und **lokal getestet** für Serialisierung.

## 2. Cancellation kann Worker-I/O nicht freigeben

Ein Lock darf nicht freigegeben werden, obwohl der Executor noch einen Cube-Aufruf bearbeitet. Ein eigener Worker, Entry-Serialisierung und Schedule-Locks verhindern Überlappung. Cancellation-/Overlap-/Shutdowntests schützen den Pfad. **Lokal getestet**.

## 3. Readback ist Refresh, nicht Quittung

Der Sollwert kann mehrere Sekunden nach dem Radiogramm noch alt bleiben. Readback aktualisiert HA, vergleicht aber nicht den angeforderten Wert und löst keinen Hardwarefehler aus. **Live verifiziert** mit Sollwertverzögerung.

## 4. Fehlendes M unterscheidet sich von fehlendem C/L

Leeres oder semantisch ungültiges M darf Geräte-/Registrylisten nicht fälschlich löschen. Vollständiges M wird vor C/L ausgewertet. C/L erzeugen konservative Fallback-Geräte; Registry-Cleanup bleibt bis zu drei stabilen vollständigen M-Polls gesperrt. **Lokal getestet**.

## 5. C/L-Fallback rekonstruiert keine Pairing-Daten

Generic Fallback kann Sichtbarkeit erhalten, aber keine verlorenen Pairing-/Raum-/Linkdaten wiederherstellen. Names und Rooms bleiben konservativ. Physisches Re-Pairing bleibt außerhalb der Integration. **Lokal getestet**.

## 6. Seriennummern und RF-Adressen sind Identitätsgrenzen

RF-Adressen sind Transportbezüge, keine öffentlichen Namen oder Seriendaten. Cube-Identität wird serialgebunden validiert. Vollständige M-Namen werden serialgebunden gehalten; Home-Assistant-User-Namen haben Vorrang. Migrationen, Adresswechsel und Namenscache sind **lokal getestet**.

## 7. 15-Minuten-Batterie-Haltezeit reduziert Flapping

Batterieflags können über Minuten/Stunden kommen und gehen, während der Cube neu synchronisiert. Die Integration hält Low-Battery 15 Minuten, interpretiert dies aber nicht als endgültige Batterie-Diagnose. Historisch **live verifiziert**.

## 8. Wochenprogramme brauchen 0,5-°C- und 24:00-Regeln

Der Library-Encoder darf keine halben Grade verlieren und muss Perioden validieren. `schedule.py` codiert 0,5 °C, Endpunkt 24:00 und geänderte Tage. Copy-/by-day-/Dry-run-Funktionen sind **lokal getestet**.

## 9. 8–13 Schaltpunkte bleiben hardwareseitig gesperrt

Das zweite 7+6-Telegramm ist nicht live belegt. Die Integration lehnt 8–13 Punkte ab statt eine Hardwareannahme vorzutäuschen. **Lokal getestet**; Live-Ack **UNBEKANNT**.

## 10. Radio-Writes benötigen Pending-State

Ein alter HA-Snapshot darf identische Änderungen nicht unterdrücken oder duplizieren. Climate-Entities halten Pending-Sollwert/Modus bis zum nächsten Coordinator-Snapshot. Duty-Cycle-Schreibgrenzen werden geprüft. **Lokal getestet** und historisch live beobachtet.

## 11. Schedule-Partialfehler brauchen Per-Target-Status

Mehrfach-Copy kann gelungene Targets erneut markieren, wenn ein anderer Target fehlschlägt. Derzeit bleiben alle betroffenen Tage als „changed“ markiert. Per-Target-UI-Status ist offen.

## 12. Diagnostics dürfen keine privaten Payloads publizieren

Host, Seriennummer, Name, RF-Adresse, Titel und Raw Frames werden geschwärzt. Diagnostics enthalten Counts, Status und redigierte Korrelationswerte. **Lokal getestet**.

## 13. HA-Teststack niemals einzeln bumpen

HA-Core, pytest-homeassistant und habluetooth sind gekoppelt. `requirements_test.txt` pinnt HA/PHA zusammen und habluetooth passend zum Fixture-Patch. `habluetooth 9.0.0` allein ist im HA-Testschritt fehlgeschlagen. Separater 2026.12.4 Stack ist **lokal und per CI verifiziert**.

## 14. httpx/respx muss in separaten Pytest-Prozessen laufen

Ein gemeinsamer HA-/Pure-Prozess kann `httpx` vor `httpx2.alias_httpx()` importieren. HA- und Pure-Suite laufen deshalb separat; Coverage wird angehängt. **Lokal getestet** in WSL Python 3.14.

## 15. Software-Fallback ist kein Hardware-Readback

C/L-Fallback-Geräte beweisen keine wiedergewonnene Pairing-/Geräteregistrierung. Erst echtes `L:`/vollständiges M ist Live-Beleg. Die aktuelle Hardware bleibt nach Restart/Batterieaktion `L:`-leer. **Live verifiziert**.

## 16. Public Write-Aktionen brauchen Post-Readback

Issue-/PR-Close und Merge sind erst vollständig, wenn Remote, Branch, Commit, PR-Status und Text live geprüft wurden. Issue #78 wurde so geschlossen.

## 17. Quality Scale ist kein Freigabesersatz

Gold impliziert nicht Platinum. `async-dependency` und `strict-typing` bleiben offen. Releasegate benötigt Integration, Live/HAOS, Security/API und Gesamtrisiko. **Manifest- und CI-belegt**.

## 18. V2-M-Payload kann ein abschließendes Daylight-Saving-Byte haben (2027-01-01)

**Lektion:** Ein Payload kann strukturell vollständig sein und sich dennoch um genau ein V2-Daylight-Saving-Byte von `len(data)` unterscheiden.

**Fix:** `pos == len(data)` oder `pos + 1 == len(data)` nur bei V2-Magic/Version und genau einem terminalen Feld akzeptieren. Zwei oder mehr Tail-Bytes bleiben ungültig.

**Regression:** Parser- und Rebuild-Tests bestanden; Live-Beleg ergab 6 Räume/9 Geräte und löste `m_message_missing`.

**Evidenz:** `LIVE VERIFIZIERT` am realen Cube 2027-01-01; kein Hardware-Write.

## Offene Entscheidungen

- echter async Cube-Dependency-/Strict-Typing-Pfad;
- Live-Inclusion-/Pairingprodukt;
- 7+6-Wochenprogramm-Ack;
- 8–13 Schaltpunkt-Semantik;
- Ursache für Raum-Cross-Talk;
- genaue Duty-Cycle-/Stale-L-Semantik;
- langfristige Link-/Battery-Recovery.

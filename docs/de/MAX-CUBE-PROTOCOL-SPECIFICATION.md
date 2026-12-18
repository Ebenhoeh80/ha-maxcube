# MAX!-Cube-Protokoll-Spezifikation

**Status:** Technische Referenz — lebendes Dokument

**Version:** 1.9.14

**Datum:** 2026-12-18
**Sprache:** Deutsch; englische Hauptfassung: [MAX-CUBE-PROTOCOL-SPECIFICATION.md](../MAX-CUBE-PROTOCOL-SPECIFICATION.md)

> **Geltungsbereich:** Diese Spezifikation beschreibt das lokal implementierte eQ-3-/ELV-MAX!-Cube-Protokoll und das Verhalten dieser Integration. Sie ist keine offizielle eQ-3-Spezifikation. Die Vendor-Dokumentation ist lückenhaft und Firmwarefelder können unterschiedlich interpretiert werden. Jede Aussage ist als **Hersteller-/Vendorquelle**, **implementierungsabgeleitet**, **live getestet** oder **Annahme/offene Lücke** gekennzeichnet. Keine Secrets, Stream-URLs, privaten IP-Adressen, Seriennummern oder Geräte-IDs werden veröffentlicht.

## Executive Summary

Das MAX!-Cube-Protokoll ist ein zeilenbasiertes TCP/UDP-Protokoll für das LAN-Gateway. Der Kernablauf ist:

1. TCP-Port `62910` öffnen.
2. anfängliche `H:`, `M:`, `C:` und `L:`-Nachrichten lesen.
3. kurze Einzelverbindungen für Polls verwenden.
4. Radio-Setpunkte über Base64-codierte `s:`-Nachrichten senden.
5. ausgehende Befehle mit `L:`-Liveframe und `S:`-Status korrelieren.
6. die Cube-IP bei Änderung über UDP-Port `23272` neu suchen.

Gut unterstützt:

- Discovery und Seriennummer;
- H-/M-/C-/L-/S-Parsing;
- Räume, Geräte, Klima, Ventile, Batterie und Linkstatus;
- Solltemperatur, Modus und Wochenprogramm;
- Wallthermostat-Displaymodus;
- Reboot-Datagramm;
- konservative Registry-Bereinigung und Stale-Erkennung.

Offene oder schwach belegte Bereiche:

- Pairing `n:`/`N:`/`x:`;
- Reset/Factory-Reset `a:`;
- Device-Delete `t:`;
- Crypto-/Remote-Protokolle `D:`, `E:`, `B:`, `G:`, `J:`, `P:`, `O:`, `V:`, `W:`;
- einzelne Firmwareabhängige C-/L-Felder.

**Gesamtbewertung:** **B – produktionsreif für den dokumentierten Kern, nicht vollständige Vendor-Referenz.**

## Inhaltsverzeichnis

1. [Vertrauensstufen](#vertrauensstufen)
2. [Terminologie und Objektmodell](#terminologie-und-objektmodell)
3. [Architektur](#architektur)
4. [Transport und Netzwerk](#transport-und-netzwerk)
5. [Nachrichtengrammatik](#nachrichtengrammatik)
6. [Discovery](#discovery)
7. [H: Hello](#h-hello)
8. [M: Metadaten](#m-metadaten)
9. [C: Konfiguration](#c-konfiguration)
10. [L: Livezustand](#l-livezustand)
11. [S: Befehlsstatus](#s-befehlsstatus)
12. [Ausgehende Radiobefehle](#ausgehende-radiobefehle)
13. [Pairing und seltene Nachrichten](#pairing-und-seltener-nachrichten)
14. [Zustand und Synchronisation](#zustand-und-synchronisation)
15. [Fehlerhandling und Recovery](#fehlerhandling-und-recovery)
16. [Registry und Entities](#registry-und-entities)
17. [Sicherheit](#sicherheit)
18. [Interoperabilität](#interoperabilität)
19. [Gap-Analyse](#gap-analyse)
20. [Qualitätsbewertung](#qualitätsbewertung)

---

## Vertrauensstufen

| Label | Bedeutung |
|---|---|
| **Vendor/Quelle** | Community- oder Vendor-nahe Dokumentation, mit bekannten Unsicherheiten. |
| **Implementierungsabgeleitet** | Direkt aus Code abgeleitet und typisiert. |
| **Live getestet** | Gegen Cube oder HA-Instanz beobachtet. |
| **Annahme** | Plausible Annahme, nicht ausreichend validiert. |
| **Offene Lücke** | Kein kompatibler Livebeleg vorhanden. |

### Quellen

- [Bouni-`max-cube-protocol`-Repository](https://github.com/Bouni/max-cube-protocol)
  - [Protokollübersicht](https://github.com/Bouni/max-cube-protocol/blob/master/protocol.md)
  - [H-Nachricht](https://github.com/Bouni/max-cube-protocol/blob/master/H-Message.md)
  - [M-Nachricht](https://github.com/Bouni/max-cube-protocol/blob/master/M-Message.md)
  - [C-Nachricht](https://github.com/Bouni/max-cube-protocol/blob/master/C-Message.md)
  - [L-Nachricht](https://github.com/Bouni/max-cube-protocol/blob/master/L-Message.md)
  - [S-Nachricht](https://github.com/Bouni/max-cube-protocol/blob/master/S-Message.md)
- Lokaler `maxcube-api`-Implementierungsstand
- Livebelege und Tests in diesem Repository

## Terminologie und Objektmodell

| Objekt | Bedeutung |
|---|---|
| Cube | LAN-Gateway und Funkbrücke. |
| Heizkörperthermostat | Gerätetyp 1/2, Klima, Ventil und Wochenprogramm. |
| Wandthermostat | Gerätetyp 3, Raumtemperatur/Sollwert/Display. |
| Fenster/Türkontakt | Gerätetyp 4, offen/geschlossen, wenn gemeldet. |
| Eco/Push-Button | Gerätetyp 5, eingeschränkte Unterstützung. |
| Raum | Logische Gruppe. |
| Gruppen-/Raum-RF-Adresse | 3-Byte-Hex-Adresse für Raum/Gruppenbefehle. |
| Geräte-RF-Adresse | 3-Byte-Hex-Adresse im L-Frame. |
| Seriennummer | 10-stellige alphanumerische Cube-/Geräteidentität. |

## Architektur

```text
Home Assistant
  -> Coordinator/Worker
  -> LinkStatusMaxCube / maxcube-api
  -> UDP 23272 Discovery
  -> TCP 62910 Poll/Send
  -> MAX! Cube
  -> 868 MHz Devices
```

Es gibt einen einzigen Worker pro Entry. Alle Polls, Befehle und Disconnects werden serialisiert, damit kein paralleler Socketzugriff den Single-Client-Port des Cube blockiert.

## Transport und Netzwerk

| Parameter | Wert | Vertrauenslevel |
|---|---:|---|
| TCP-Datenport | 62910 | Hoch |
| UDP-Discovery | 23272 | Hoch |
| Standard-Pollintervall | 60 s | Hoch |
| Minimum-Pollintervall | 30 s | Hoch |
| Maximum-Pollintervall | 600 s | Hoch |
| Discoverytimeout | 2 s | Hoch |
| TCP-Erreichbarkeitstest | 3 s | Hoch |
| Rediscovery-Cooldown | 300 s | Hoch |
| Einzelretry nach Drop/Reset | 1 s später | Hoch |

Der Cube hält laut Dokumentation/Implementierung nur einen Client. Daher wird die Verbindung pro Poll kurz geöffnet und wieder geschlossen.

## Nachrichtengrammatik

Eine Zeile beginnt mit einem Type-Zeichen und `:`, gefolgt von Argumentdaten, abgeschlossen mit CRLF:

```text
TYPE:<Daten>\r\n
```

Eingehende Kernnachrichten:

- `H:` Hello
- `M:` Metadaten
- `C:` Konfiguration
- `L:` Livezustand
- `S:` Befehlsantwort
- `A:` Acknowledge
- `N:` neues Gerät

Ausgehende Kernnachrichten:

- `m:` Metadaten schreiben
- `c:` Konfiguration lesen
- `l:` Livezustand lesen
- `s:` Radio-Funkbefehl
- `n:`/`x:` Inklusion
- `q:` Quit
- `z:` Wakeup
- `t:` Gerät löschen
- `a:` Factory reset

## Discovery

Discovery-Datagramm enthält `eQ3Max*`, ein NUL und Platzhalter-Seriennummern plus `I`. Antwort-Prefix `eQ3MaxAp`. Die Seriennummer ist genau 10 Großbuchstaben/Ziffern.

Die Antwortadresse wird nur übernommen, wenn:

- das Geräteserial mit dem Entry übereinstimmt;
- der TCP-Datenport erreichbar ist;
- das Serialfeld nicht leer ist.

## H: Hello

Beispiel:

```text
H:KEQ0523864,097f2c,0113,00000000,477719c0,00,32,0d0c09,1404,03,0000
```

Lokaler Parser liest:

| Index | Feld | Parsing |
|---:|---|---|
| 0 | Seriennummer | ASCII |
| 1 | RF-Adresse | Hex/ASCII |
| 2 | Firmware | Hex-String |
| 5 | Duty Cycle | Hex, 0–100 |
| 6 | Freie Speicherplätze | Hex |

Unknown-, HTTP-ID-, Datum-, Zeit-, State- und NTP-Felder bleiben offen/abgesichert.

## M: Metadaten

Format:

```text
M:<index>,<count>,<Base64>
```

Die vollständige Liste wird nur aus einer lesbaren finalen Blockfolge ersetzt. Räume:

```text
room-id 1
room-name-length 1
room-name UTF-8
group-RF-address 3
```

Geräte:

```text
device-type 1
RF-address 3
serial 10
name-length 1
device-name variable
room-id 1
```

Device types:

| Wert | Typ |
|---:|---|
| 0 | Cube |
| 1 | Heizkörperthermostat |
| 2 | Heizkörperthermostat Plus |
| 3 | Wandthermostat |
| 4 | Fenster-/Türkontakt |
| 5 | Eco-/Push-Button |

Die letzte vollständige M-Liste wird gespeichert und bei fehlendem M wiederverwendet.

## C: Konfiguration

Format:

```text
C:<RF-Adresse-Hex>,<Base64>
```

Bekannte Heizkörperfelder:

| Relativer Offset | Feld |
|---:|---|
| 12 | Komforttemperatur ×2 |
| 13 | Eco-Temperatur ×2 |
| 14 | Maximum ×2 |
| 15 | Minimum ×2 |
| 16 | Temperatur-Offset |
| 17 | Fenster-Offen-Sollwert ×2 |
| 18 | Fenster-Offen-Dauer ×5 Minuten |
| 19 | Boost-/Ventilfeld |
| 1A | Entkalkung Tag/Stunde |
| 1B | Maximale Ventilstellung |
| 1C | Ventil-Offset |
| 1D ff. | Wochenprogramm |

Offenes Feld: Herstellerabhängige C-Konfigurationen werden nicht komplett abgedeckt.

## L: Livezustand

### Subnachricht

```text
[length][RF-address 3][unknown 1][flags1][flags2][device fields...]
```

Die Subnachrichtenlänge gibt die folgenden Bytes an; Gesamtgröße = Längenbyte + 1.

### Flags

Die L-Bitsemantik ist aus Community-/Implementierungsquellen abgeleitet und teilweise firmwareabhängig:

- mode;
- DST;
- gateway/panel;
- link status;
- battery;
- initialized;
- answer;
- error;
- validity.

### Heizkörper

| Offset | Feld |
|---:|---|
| 7 | Ventilposition |
| 8 | Solltemperatur/Modusbyte |
| 9–10 | Actual temperature oder Date/Time |
| 11 | Time-until |

Solltemperatur:

```text
(byte8 & 0x7F) / 2 °C
```

Isttemperatur im Heizkörperrahmen:

```text
MSB aus byte9 bit 0
LSB byte10
value / 10 °C
```

Wenn der Wert `0` ist, wird `None`/unbekannt verwendet. Istwerte erscheinen nur manchmal, typischerweise nach Ventil-/Sollwerttätigkeit.

### Wandthermostat

9-Bit-Isttemperatur:

```text
MSB = byte8 bit 7
LSB = byte12
value / 10 °C
```

### Fensterkontakt

Wenn Flags2 vorhanden ist, werden die unteren zwei Bits als offene/geschlossene Statusmaske ausgewertet. Bei 6-Byte-Shortframes bleibt der Zustand unbekannt.

## S: Befehlsantwort

```text
S:<duty hex>,<result>,<free slots hex>
```

| Ergebnis | Bedeutung |
|---:|---|
| 0 | verarbeitet |
| 1 | verworfen |

Queue-Length wird vom Cube nicht gemeldet. `pending_telegrams` ist eine lokale Beobachtung.

## Ausgehende Radiobefehle

### Solltemperatur/Modus

Ein Byte codiert Temperatur und Modus:

```text
7 MSB: temperature * 2
2 LSB: mode
```

Mode:

| Wert | Modus |
|---:|---|
| 0 | Auto |
| 1 | Manual |
| 2 | Vacation |
| 3 | Boost |

Flag-Bytes bestimmen die Adressierung: `000440000000` (Flag `04`) wirkt als Raumgruppenbefehl und erreicht alle
Thermostate mit dieser Raum-ID; `000040000000` (Flag `00`) adressiert das einzelne Gerät. Die Integration nutzt
in der nicht veröffentlichten Version Flag `00` (Kandidat für die Korrektur, mittlere Konfidenz: zwei Befehle
in einer kleinen Stichprobe, kein anderer Raum änderte sich in 6 min; siehe `ENGINEERING.md`, Abschnitt 11).
Die Modus-Bits bleiben im Wert, zum Beispiel 21,5 °C Manuell ist 43 + 64 = 107 (`6B`).

### Programm

Ein 16-Bit Wort besteht aus:

- 7 MSB: Temperatur ×2;
- 9 LSB: bis Uhrzeit in 5-Minuten-Einheiten.

Der lokale Code schreibt maximal 7 Punkte pro Telegramm und prüft die Radiodutybegrenzung.

### Display

```text
04 = Isttemperatur anzeigen
00 = Solltemperatur anzeigen
```

## Pairing und seltene Nachrichten

Nicht im Kern implementiert:

- `n:`/`N:` Pairing;
- `x:` Cancel-Inclusion;
- `T:` Delete Device;
- `a:` Factory Reset;
- `D/E` Crypto;
- `B/G/J/P/O/V/W` Cloud/Remote/Hub Data;
- `U/F/R/Z` Vendor-/Remote-/Wakeup-Funktionen.

Diese bleiben aus Sicherheits-, Firmware- und Verifikationsgründen ausgeschlossen.

## Zustand und Synchronisation

```text
1. H/M/C/L lesen
2. Snapshot erzeugen
3. Snapshot einfrieren
4. Geräte/Entities synchronisieren
5. Poll in 30–600 s
6. S/L-Korrelation ausführen
7. Registry-Guard prüfen
```

M-Stabilität:

- vollständige und identische M-Liste;
- mindestens 3 reguläre vollständige Polls;
- Schreib-Rücklese invalidiert den Stabilitätszähler;
- ein leerer oder fragmentierter M-Frame setzt ihn zurück.

Beobachtetes Verhalten nach einem Befehl (25.11.2026, ein Thermostat, und 04.12.2026, Büro und
Wohnzimmer; beide Reihen auf die Ausgangswerte zurückgesetzt):

- eine Sollwertänderung ist am 25.11.2026 nach ca. 2 s bis 4 s in der Rücklesung sichtbar; am
  04.12.2026 brauchten die Heizkörper-Thermostate dagegen ca. 1 bis 3 min, bis Sollwert und Istwert im
  regulären Poll erschienen;
- nach einem Sollwertbefehl meldet das Heizkörper-Thermostat ohne Istwert (null) für 1 bis 3 min, danach
  einen Wert; Wand- und Kinderzimmer-Thermostat melden ohne Befehl einen Wert;
- ein Sollwertbefehl kann den Sollwert eines Thermostats in einem anderen Raum verändern (drei Fälle,
  eine Messreihe, beide Richtungen; mittlere Konfidenz). Ein Kandidat ist das Gruppen-Flag `04` (siehe Ausgehende Radiobefehle); eine Raumcode-
  Abweichung zwischen `C:` und `M:` ist nur eine Hypothese. Siehe `ENGINEERING.md`, Abschnitt 11.

**Vertrauen:** hoch für das Implementierungsverhalten und die Istwert-Lücke; mittel für das physische
Funk-Timing und für Effekte über Räume hinweg.

## Fehlerhandling und Recovery

| Fehler | Recovery |
|---|---|
| Port blockiert | einmalige Wiederholung nach 1 s |
| Timeout | kein Timeout-Retry, Rediscovery/Backoff |
| anderer Cube unter alter Adresse | serial mismatch, kein Geräte-Mixing |
| leere M-Liste | Liste behalten, Repair-Hinweis |
| kurzer Poll/Fragment | keine automatische Registry-Löschung |
| Duty >=90% | Schreibbefehl ablehnen |
| H ohne Serial | bekannte Cube-Seriennummer aus Entry behalten |

## Registry und Entities

Die Device-ID ist die RF-Adresse, Cube-ID die Seriennummer. Die IP-Adresse ist nie Identität.

Registry-Löschung erfolgt erst nach:

- vollständigem M;
- nicht leerer Liste;
- drei identischen vollständigen M-Polls;
- stabiler Serial-/Hub-Identität.

Manuelle Löschung bleibt möglich, wenn die automatische Liste unverlässlich ist.

## Sicherheit

- kein Authentication auf der lokalen TCP/UDP-Ebene;
- Serial ist kein kryptografischer Nachweis;
- keine privaten IP-, Serial-, Namen- oder Telegrammdaten in öffentlichen Logs;
- Telegramm- und RF-Adressen werden in Diagnostics pseudonymisiert;
- Reset/Pairing/Factory/Delete sind nicht als öffentliche Befehle exponiert.

## Interoperabilität

Hohe Kompatibilität für:

- H/M/C/L/S;
- Setpoint/Mode;
- Week schedule;
- 30/60/90 s polls;
- discovery and serial migration.

Unvollständig oder firmwareabhängig:

- 8–13 point schedule;
- boost/vacation actual temperature;
- short L frames;
- H unknown fields;
- A/N/X pairing;
- crypto and remote proxy;
- second-party firmware versions.

## Gap-Analyse

| Fehlende Information | Wahrscheinliche Ursache | Rechercheweg | Risiko |
|---|---|---|---|
| Exakte H-Felder nach Index 6 | Community-Doku unvollständig | Multi-Firmware-Captures | Mittel |
| Vollständige L-Bits pro Gerätetyp | Firmwareabhängigkeit | Live-C/Live-L-Captures | Hoch |
| Pairing `N/n/x` | Nicht implementiert aus Sicherheitsgründen | Labor-Cube | Hoch |
| A/T/Delete/Reset | Destruktive Befehle | Docs + beschränkte Hardwaretests | Hoch |
| C-Schedule Edge 8–13 Slots | Vendor-Unklarheit | Real Cube write/read | Mittel |
| Boost/Vacation-Isttemperatur | Keine eindeutige Feldregel | Mode/capture correlation | Mittel/hoch |
| 0x22 Raumkorrektur-Langlebigkeit | Live-Evidence, kein Restart-Test | Cube-Reboot und Wochenplanwechsel | Mittel |
| S-Queue/ACK Timing | Kein Queue-Feld | Controlled command soak | Mittel |
| Firmware 1.1.3 vs aktuell | Keine Vendor-Versionmatrix | 2–3 firmware samples | Hoch |
| UDP Reboot error semantics | Sende-only implementation | Real reboot test | Niedrig/mittel |

## Qualitätsbewertung

### Gesamtbewertung: **B – production-ready für den dokumentierten Kern**

| Dimension | Grade | Begründung |
|---|---|---|
| Vollständigkeit Kern | A-/B | H/M/C/L/S gut abgedeckt |
| Konsistenz | B | widerspruchsfreie Implementierungsdocs, aber Vendor-Reste |
| Nachvollziehbarkeit | B+ | Code, Tests, Runbook und Livebelege vorhanden |
| Testabdeckung | B+ | reine und HA-Regressionen, hardwareabhängige Teile bleiben offen |
| Wartbarkeit | A-/B | modulare Parser, Snapshot, Worker, Diagnostics |
| Vendor-Vollständigkeit | D | Pairing, Crypto, Reset, Delete und seltene Nachrichten fehlen |
| Interoperabilität | B | kurz sitzungsbasierter Single-Client-Ansatz |

### Vertrauensstufen insgesamt

- **Hoch:** Netz, H/M/L/S, M rebuild, C schedule parsing, mode/setpoint commands, worker serialisation, identity guard.
- **Mittel:** C unknown fields, wall actual temperature, 8–13 schedule points, some flag layouts.
- **Niedrig:** Pairing, crypto, cloud, reset/delete, vendor firmware differences.

## Live-Wiederherstellung bei M-Verlust und C/L-Fallback (18.12.2026)

### Beobachteter Verlauf

1. Der Cube war auf TCP-Port 62910 mit Firmware 275 erreichbar.
2. Eine rein lesende Probe fand eine leere oder fehlende M-Konfiguration und keine nutzbare Geräteliste.
3. Die Begleit-App stellte das serialgebundene Cache-Layout mit 6 Räumen und 9 Geräten über bestätigte Metadatenblöcke wieder her.
4. Anschließende H/M/C/L-Lesevorgänge meldeten wieder eine live M-Konfiguration.
5. Home-Assistant-Polls lieferten Sollwerte, Wochenprogramme, Ventilwerte und verfügbare Istwerte, wenn das L-Frame das 9-Bit-Feld enthielt.

### Protokollinterpretation

- `M:` bleibt maßgeblich für Namen sowie Raum-/Geräte-Topologie.
- `C:` liefert Typ-, Raum- und Serienhinweise im Recovery-Fallback.
- `L:` liefert Livezustände und kann Soll-, Ventil-, Modus- und Isttemperaturfelder enthalten.
- Leere oder unbekannte L-Felder bleiben unbekannt. Eine 0 am Heizkörper-Istwert wird nicht als gemessene 0 °C ausgegeben.
- Ein Fallback-Gerät darf ein vorhandenes M-Geräteobjekt nicht ersetzen oder mutieren.
- Pairing (`N:`/`n:`/`x:`) wird aus C/L nicht abgeleitet und nicht als automatischer Recovery-Pfad ausgeführt.

### Nachweis und Release

- Live-M/C/L-Recovery ist Hardware-Evidenz, kein Anspruch auf vollständige 9-Bit-Istwerte jedes Heizkörpers.
- HA v1.9.14 dokumentiert und implementiert den konservativen C/L-Fallback.
- app-maxcube v1.1.3 bietet den geschützten serialgebundenen M-Restore-Pfad.
- Der HACS-Installationsstand kann hinter dem GitHub-Release liegen, bis der HACS-Repository-Cache aktualisiert wurde.

## Referenzstatus

Diese Dokumentation ist eine Referenz für den implementierten und live getesteten Kern. Sie ist keine Behauptung vollständiger Vendor-Kompatibilität. Jede Implementierung außerhalb des Kernes muss als experimentell gelten, bis Firmware und Hardwaretest sie bestätigen.

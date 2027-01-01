# API- und Integrationsvertrag

**Status:** Technische Referenz — implementierungsabgeleitet

**Version:** 1.9.16 (Dokumentationsprüfung 2027-01-01)

**API-Status:** Öffentliche Home-Assistant-Services und Entities sind unterstützte Verträge; interne Coordinator-/Cube-Methoden sind Implementierungsdetails und können sich ändern.

**Sprache:** Deutsch; englisches Gegenstück: [API.md](../API.md)

Dieses Dokument beschreibt die öffentliche Home-Assistant-Schnittstelle der Integration `maxcube_local`. Es beschreibt keine undokumentierten Firmwarebefehle oder privaten Speicherwerte.

## Vertragsstatus

- Stabil: Config-Entry-Setup, Entity-Plattformen, Reconnect sowie Schedule-Lese-/Schreib-/Copy-Services und die hier aufgeführten Diagnostics-Kategorien.
- Freigabe erforderlich: Reboot sowie Schedule-Writes, die Radiotelegramme senden.
- Keine Garantie: Live-Radio-Quittung, 8–13-Schaltpunkt-Unterstützung und Hardwareannahme von Raumänderungen.
- Intern: Coordinator-Methoden, Cache-Feldnamen und Cube-Transport-Helfer können sich ohne öffentlichen API-Versprechen ändern.
- Sicherheit: Das MAX!-Wire-Protokoll ist unauthentifiziert; nur in einem vertrauenswürdigen LAN/VLAN betreiben.

## Home-Assistant-Entities

Die Integration stellt bereit:

| Platform | Zweck |
|---|---|
| Climate | Heizkörper-/Wandthermostat, Sollwert, Modus und Presets |
| Sensor | Isttemperatur, Ventilstellung, Funkauslastung und freie Speicherplätze |
| Binary sensor | Batterie, Einrichtung, Funkfehler, Datenempfang und Fensterkontakte |
| Button | Cube-Neustart und Wandthermostat-Displaymodus |
| Reconnect-Aktion | aktuelle Verbindung schließen und alle Daten erneut lesen |

Entity-IDs werden aus Home-Assistant-Raum-/Gerätenamen abgeleitet. Funkadressen und Seriennummern bleiben interne Identitäten und dürfen nicht in öffentlichen Issues oder Logs erscheinen.

## Reconnect-Service

`maxcube_local.reconnect`

Verbindet den gewählten Config Entry neu und liest den Cube-Zustand erneut. Der Dienst ist lesend: kein Reset, kein Reboot und kein Geräte-/Metadatenlöschen.

Optionales Feld:

- `entry_id`: Config Entry für den Reconnect. Kann entfallen, wenn nur ein Eintrag verwendet wird.

## Reboot-Service

`maxcube_local.reboot`

Startet den gewählten Cube über einen serialvalidierten Wartungsbefehl neu. Erforderliches Feld:

- `entry_id`: Config Entry des Cube.

Dies ist eine Schreibaktion mit kurzer Ausfallzeit. Kein Werksreset, kein Pairing und keine Geräte-/Metadatenlöschung. Dieselbe Implementierung steht über die Reboot-Button-Entity bereit.

## Wochenprogramm-Services

### `maxcube_local.get_schedule`

Liest das Wochenprogramm eines Heizkörperthermostats über eine Climate-Entity.

### `maxcube_local.set_schedule`

Schreibt ein Programm auf einen oder mehrere Heizkörperthermostate.

Felder:

- `days`: Wochentage;
- `periods`: Perioden für die gewählten Tage;
- `by_day`: eigene Perioden je Wochentag;
- `dry_run`: nur prüfen, ohne Funktelegramm.

Die letzte Periode muss `24:00` enden. Temperaturen nutzen Halbe-Grad-Schritte. Die Aktion lehnt Schreiben ab, wenn der Funkauslastungsgrenzwert überschritten würde oder das Ziel kein Heizkörperthermostat ist.

### `maxcube_local.copy_schedule`

Kopiert das Programm eines Quellen-Thermostats auf Ziel-Heizkörperthermostate.

Felder:

- `source`: Quelle als Climate-Entity;
- `targets`: Ziel-Climate-Entities;
- `days`: optionaler Wochentagsumfang.

## Wochenprogrammkarte

Die optionale Lovelace-Karte `custom:maxcube-schedule-card` wird als Frontend-Ressource registriert. Sie bietet Quelle/Ziel, Wochentagsauswahl, Copy und lokale Programmbearbeitung. Sie ruft `maxcube_local.set_schedule` auf und implementiert kein separates Cube-Protokoll.

Kartenfelder:

- `entity`: optional eine einzelne Climate-Entity;
- `entities`: optional eine Entity-Liste;
- `title`: optionaler Kartentitel;
- `size`: `small`, `medium` oder `large`.

Kartenschreibaktionen unterliegen denselben Regeln für Validierung, Dry-Run, Duty-Cycle und Readback.

## Climate-Zustandsvertrag

Der unveränderliche `CubeSnapshot` enthält:

- Cube-Serial, Firmware, Funkauslastung und freie Speicherplätze;
- einen `DeviceState` je RF-Adresse;
- Raumnamen je Raum-ID;
- Warteschlangen-, Telegramm- und Linkverlustdaten.

Ein `DeviceState` enthält:

- RF-Adresse, Typ, Serial, Name und Raum-ID;
- Batterie Roh-/gehaltenen Zustand;
- Modus, Soll-/Isttemperatur;
- Ventilstellung;
- Fensterzustand;
- Komfort-, Eco-, Minimal- und Maximaltemperatur;
- Wochenprogramm;
- Einrichtung, Fehler, Funkstörung und Datenstale-Zustand.

`None` bedeutet unbekannt oder nicht geliefert. Die Integration erfindet weder eine fehlende Isttemperatur noch einen fehlenden Sollwert.

## Fehlendes M und Namenscache

Bei fehlendem, semantisch leerem oder unlesbarem `M:` gilt:

- `m_message_missing=True`;
- C/L-Fallback kann konservative Geräte erzeugen;
- das letzte vollständige M-Layout bleibt im Speicher;
- das letzte vollständige M-Base64-Payload und serialgebundene Gerätenamen werden lokal gespeichert;
- ein vollständiges M-Payload ersetzt generische Namen und Raumhinweise;
- ein ausdrücklich in Home Assistant gewählter `name_by_user` hat Vorrang.

Persistente Datenstruktur:

```text
m_message: vollständiges Base64-M-Payload oder leer
device_names: {Geräteserial: originaler oder zwischengespeicherter Name}
saved: UTC-Zeitstempel
```

Die Speicherung bleibt lokal beim Home-Assistant-Config-Entry. Seriennummern, Namen und Raumnamen sind vor öffentlichen Supportunterlagen zu redigieren.

## Neuaufbau und Schreibschutz

- Cube-Poll und -Befehle werden in einem executor worker serialisiert.
- Cubes erlauben nur einen TCP-Client; dauerhafte Verbindungen werden nicht gehalten.
- Registry-Bereinigung verlangt eine vollständige, stabile Liste in drei aufeinanderfolgenden Abfragen.
- M-/Fallback-Namen lösen keinen Geräte-Schreibbefehl aus.
- Pairing, Reset, Werksreset und rohe Metadatenbefehle sind nicht exponiert.
- Ein veralteter Snapshot wird nicht als Hardwarebestätigung zurückgeschrieben; Read-back ist nur Zustandsaktualisierung.

## Diagnostics

Diagnostics enthalten Betriebsdaten und Vertrauensebene, keine rohen Serial-/Namen-/IP-Daten:

- aktueller M-Missing-Zustand;
- aufeinanderfolgende fehlende M-Abfragen;
- stabile vollständige M-Abfragen;
- Alter der stabilen Geräteliste;
- Funkauslastung und freie Speicherplätze;
- leere L-Antworten und gesendete/bestätigte/verworfenene Telegramme;
- Linkverlust und Datenstale-Zustände.

## Kompatibilität

- Mindest-Core: Home Assistant 2025.3.
- Abhängigkeit: `maxcube-api>=0.4.3`.
- Explizite HA-Gerätenamen bleiben über Reconnect und Cache-Fallback bestehen.
- Raum-/Gerätemetadaten bleiben getrennt von der Home-Assistant-Registry-Identität; Namen und RF-Adressen sind keine Zugangsdaten.

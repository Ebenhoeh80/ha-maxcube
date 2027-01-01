> Deutsche Übersetzung von docs/ENGINEERING.md. Maschinell erstellt, Muttersprachlerprüfung offen.

# Technische Notizen: Architektur, Fehlerbilder, Messungen, Qualitätsprüfungen

Diese Seite beschreibt, wie die Integration funktioniert, wohin ihre Zeit fließt, was schiefgehen
kann und wie sie sich erholt, was automatisch geprüft wird und welche Optionen verworfen wurden
und warum. Zahlen sind gemessen, mit Datum und Methode angegeben. Letzte Aktualisierung: 2027-01-01 (API-/Lessons-Learned-Dokumentationsdurchlauf; vorheriger Release-Gate-Status für 1.9.14–1.9.16 in Abschnitt 21).

## 1. Architektur und Datenfluss

```
 Home Assistant                       Integration "maxcube_local"                      außen
 ───────────────                      ───────────────────────────                      ───────
 climate / Dienste ──► climate.py ──► coordinator.async_cube_call()  (ein Aufruf nach dem anderen)
 Poll alle 60 s ──────► coordinator._async_poll()  ──────────────────► Executor-Thread
                                                                           │ Bibliothek maxcube-api
                                                                           ▼
                                                               TCP 62910  ──────────►  MAX! Cube
 config flow ─────────► discovery.discover_cubes()  UDP 23272 Broadcast ──────────►  (findet den Cube)
 Setup / fehlgeschlagener Poll ─► coordinator._async_find_new_host()  (Seriennummer, nur erreichbare Adresse)
```

- **Eine Verbindung pro Poll.** Der Cube akzeptiert nur einen Client. Jeder Poll öffnet eine kurze
  Verbindung und schließt sie wieder, damit die MAX!-App dazwischen den Cube nutzen kann und jeder
  Poll mit einer frischen `H`-Nachricht beginnt (Funkauslastung, freie Speicherplätze). Die
  Bibliothek ist synchron: jeder Aufruf läuft im Executor, niemals auf der Event-Loop.
- **Discovery bindet lokal UDP 23272.** Der Cube adressiert seine Antwort an den Port des Absenders,
  nicht an einen beliebigen Quellport (hardwareverifiziert in `app-maxcube`, `HARDWARE-VERIFY.md` §3).
  Gehört dieser Port bereits einem anderen Prozess, liefert die Discovery kein Ergebnis, statt von
  einem Port zu senden, auf dem die Antwort nie ankommen kann.
- **Wochenprogramm:** gelesen aus den `C`-Nachrichten des Cube; geschrieben mit einer in `schedule.py`
  gebauten Nachricht (der `set_programme` der Bibliothek verliert halbe Grade); geprüft durch
  erneutes Lesen nach etwa fünf Minuten. Seit 1.8.1 wird ein Tag, der noch abweicht, einmal erneut
  gesendet; die eigene Folgeprüfung warnt nur. Schreibvorgänge werden bei 90 % Funkauslastung
  verweigert, und auch der erneute Versand hält sich an dieses Limit (siehe §3 und §7).
- **Entitäten:** Climate, Sensoren, Binärsensoren, Button pro Cube; später hinzugekommene Geräte
  erhalten ihre Entitäten beim nächsten Poll (`async_add_devices_as_they_appear`).

## 2. Nebenläufigkeit und Lebenszyklus

- **Polls, Befehle, Snapshots und Trennung teilen sich einen eigenen Worker-Thread**
  (`coordinator._async_io_call`, ein `ThreadPoolExecutor(max_workers=1)`). Ein `asyncio.Lock` würde
  freigegeben, wenn eine Home-Assistant-Aufgabe abgebrochen wird, während ihr Executor-Thread noch
  mit dem Cube spricht; der nächste Aufruf könnte dann auf dem Single-Client-Port überlappen. Ein
  zweites, unabhängiges Lock hält eine Programm-Schreibung und ihre Rücklesung zusammen. Vor 1.4.0
  liefen ein Poll und ein Befehl in verschiedenen Executor-Threads und konnten sich überlappen; ein
  Abbruch-Test beweist jetzt, dass selbst ein abgebrochener Aufruf den nächsten blockiert, bis er
  beendet ist. Kurze Verbindungsprüfungen bei Discovery, config flow und UDP-Reboot nutzen den
  gemeinsamen Executor von Home Assistant; sie sind kurz, aber nicht Teil dieser Serialisierung
  pro Eintrag.
- **Die Worker-Warteschlange ist bewusst unbegrenzt.** Sie gehört zu einem Config Entry, jeder
  Aufruf wird von seinem Aufrufer abgewartet und Aktualisierungen werden vom Coordinator
  entprellt. Ein Semaphor um `submit` würde den Abbruchfehler wieder einführen: Es würde
  freigegeben, während der Worker noch den Port des Cube hält.
- **Snapshots werden im selben Worker kopiert**, sodass die Kopie nicht mit Cube-I/O überlappen
  kann. Sie ist nicht atomar mit dem Poll: Identitätsprüfungen und Metadaten-Schreibvorgänge
  laufen auf der Event-Loop, und eine andere Aufgabe kann dazwischen einen Befehl einreihen.
  Früher lief die Kopie ohne Lock in einem anderen Executor-Thread, und ein Befehl konnte die
  Bibliotheksobjekte dabei verändern.
- **Rücklesen nach einem Befehl** wird 2 s lang zusammengefasst (Home Assistants Standard sind
  10 s, wodurch die zweite von zwei schnellen Änderungen so lange unsichtbar blieb). Es aktualisiert
  nur den Zustand von Home Assistant aus dem nächsten Poll; es ist **keine** Hardware-Bestätigung,
  und `climate.py` prüft es nicht. Gemessen am echten Cube am 2026-11-25 (C#-Gateway, separate
  Verbindung, `0x40`-Sollwert): eine sofort gestartete Lesung zeigte noch den alten Sollwert; eine
  etwa 2 s später gestartete Lesung zeigte den neuen Wert bei etwa 4 s; eine dritte Lesung bei
  etwa 11 s zeigte ihn weiterhin. Die Akzeptanz dauert auf dieser Hardware also einige Sekunden,
  sodass eine frühe Rücklesung berechtigt veraltet sein kann (siehe §4).
- **Die erste Aktualisierung liest den Cube zweimal** (`coordinator.py:157-176`, `:202-226`,
  `:249-265`, `:399-414`; `__init__.py:217`). Der Konstruktor `LinkStatusMaxCube` führt einen
  blockierenden Erstlesevorgang durch; `async_config_entry_first_refresh()` (Home Assistant Core
  2025.3, `helpers/update_coordinator.py:283-308`) ruft dann `_async_setup()` und unmittelbar
  danach `_async_refresh()` → `_async_update_data()` → `_async_poll()` → `cube.update()`. Das sind
  einmalige Kosten von etwa 2 × 700 ms beim Setup, keine wiederholte Rücklesung. Die Daten des
  Konstruktors weiterzuverwenden und den Poll zu überspringen wurde verworfen: Es würde die
  Identitätsprüfung und die Funkauslastungs-Behandlung für eine einmalige Ersparnis verändern. Ein
  Regressionstest zählt beide Lesevorgänge (`tests_ha/test_integration.py`).
- Der Eintrag hält die Cube-Adresse in seinen Daten; er wird neu geladen, wenn sich Optionen ändern.

## 3. Fehlerbilder und Wiederherstellung

| Fehler | Wirkung | Wiederherstellung / Abhilfe |
|---|---|---|
| Cube aus oder neu gestartet | alle Geräte nicht verfügbar | Polls schlagen fehl; der Cube wird über die Seriennummer gesucht (alle 5 min) |
| **Cube antwortet von seiner Werksadresse `192.0.2.1`** (noch keine DHCP-Lease) | 1.3.1 speicherte diese unerreichbare Adresse; der Eintrag blieb dauerhaft in *retry* (beobachtet 2026-11-20) | behoben in 1.3.2: eine Adresse wird nur gespeichert, wenn dort der Datenport antwortet; die Suche läuft auch beim Setup |
| Cube hat eine neue DHCP-Adresse | Polls schlagen fehl | über Seriennummer gefunden, gespeichert, Eintrag wird neu geladen |
| MAX!-App hält die einzige Verbindung | ein Poll wird verweigert | eine Wiederholung nach 1 s (nur bei verweigertem/zurückgesetztem Zustand); Timeouts werden nicht wiederholt |
| Poll und Befehl überlappen | einer wird verweigert | Aufrufe werden serialisiert (siehe oben) |
| Funkauslastung bei 90 % oder mehr | Programm-Schreibvorgänge würden verworfen | der Dienst verweigert das Schreiben; nach zehn Minuten erscheint ein Reparaturhinweis, der unter 80 % verschwindet |
| Cube länger als sechs Stunden unerreichbar | alle Geräte nicht verfügbar | Reparaturhinweis (Timer ab dem ersten fehlgeschlagenen Poll), durch den nächsten erfolgreichen Poll aufgehoben |
| Befehl erreicht den Cube nicht oder wird verweigert | die Nutzeraktion schlägt fehl | übersetzter `HomeAssistantError` (`cube_unreachable`, `command_rejected`) |
| Gerät aus dem Cube entfernt | veraltetes Gerät in Home Assistant | wird nach dem nächsten Neuladen oder Neustart aus der Registry entfernt (die Bibliothek fügt nur Geräte hinzu) |
| Leere Geräteliste nach fehlgeschlagenem Lesen | würde die Registry leeren | eine leere Liste wird niemals vertraut |
| **Low-Battery-Flag kommt und geht** (beobachtet 2026-11-20: Lücken von 1 bis 5 Minuten über Stunden bei einem Thermostat) | Sensor und Reparaturhinweis flackern; eine Automatisierung mit „on for 30 minutes" kann nicht auslösen | die Meldung wird 15 Minuten nach dem letzten Senden durch den Cube gehalten (`BatteryHold`) |
| **Nach einem Batteriewechsel behält der Cube das Gerät stundenlang im Fehler** (beobachtet 2026-11-21: `Error` von 09:41 bis 11:02, „not initialized" flackernd bis 13:12) | Status-Sensoren und Reparaturhinweis bleiben an, obwohl das Thermostat funktioniert | nicht möglich: der Cube setzt und löscht die Flags selbst, während er das Thermostat wieder einrichtet; der Hinweistext sagt das |

## 4. Wohin die Zeit fließt (gemessen)

Methode: die eigene Cube-Klasse der Integration gegen den echten Cube vom Entwicklungsrechner am
2026-11-20 (Integration getrennt, also kein Wettbewerb um die einzelne Verbindung), `cProfile` für einen Poll.

| Aktion | Eine Verbindung pro Poll (wie gebaut) | Dauerhafte Verbindung |
|---|---|---|
| Poll | Median 700 ms (601 bis 1699 ms) | 99 ms |
| Zieltemperatur setzen | Median 900 ms (erster Aufruf 1,9 s) | 198 ms |
| CPU-Zeit eines Polls | praktisch 0 (die Zeit sind `connect`/`recv`-Wartezeiten im Executor) | – |

Eine dauerhafte Verbindung wäre etwa 7-mal schneller, sperrt aber die MAX!-App aus und verzögert
die Funkauslastungs-Auslesung, deshalb wurde sie nicht gebaut. Eine Nutzeraktion wird einmal
rückgelesen: Befehl plus Rücklesung sind etwa 1,6 s, deutlich unter den 2 bis 10 s, die das Ziel
waren. Nebeneffekt des Benchmarks: sechs Sollwert-Schreibvorgänge ohne Änderung erhöhten die
Funkauslastung des Cube von 4 % auf 21 % (sie fällt von selbst ab). Identische Solltemperaturen
und Modi werden daher übersprungen, bevor ein Telegramm gesendet wird.

Am 2026-11-25 erneut am echten Cube geprüft, mit dem `CubeGateway` der App selbst (Raum 2, `0x40`
`setpoint 17.0 → 17.5 °C`, danach auf 17.0 °C zurückgesetzt): `S: dutyCycle=3`, sofortige Lesung
`Permanently / 17.0`, etwa 2 s später gestartete Lesung `Permanently / 17.5` bei +4,1 s, dritte
Lesung weiterhin `17.5` bei +10,8 s; Rücksetz-Lesung `17.0` nach 6 s. **BEOBACHTUNG:** der vom
Cube gemeldete Zustand hinkt einem Sollwert-Befehl um einige Sekunden hinterher. **INFERENZ:** die
2-s-Entprellung ist eine pragmatische Zustandsaktualisierung, keine Bestätigung; ein veralteter
Wert bei der ersten Lesung ist erwartbar und der spätere Poll korrigiert ihn. Es wurde keine
Änderung vorgenommen (P3 als dokumentiertes Verhalten geschlossen).

## 5. Qualitätsprüfungen (alle laufen in CI)

| Prüfer | Prüfung | Ergebnis |
|---|---|---|
| Ruff (E, W, F, I, B, C4, UP, SIM, RET, PL, C901, ANN) | keine Befunde | bestanden (Tests sind von PLR2004, PLC0415 und ANN ausgenommen) |
| MyPy mit den echten Home-Assistant-Typen | keine Fehler | bestanden |
| pytest, Unit-Tests (Python 3.12, 3.13) | alle bestanden | 175 bestanden, 2 xfailed (lokale Nachprüfung 2026-11-25) |
| pytest in echtem Home-Assistant-Core (2025.3 und 2026.2) | alle bestanden | 128 bestanden jeweils für 1.8.3; 147 lokal bestanden für 1.8.6 (HA 2026.10.4, 2026-11-25) |
| Coverage (beide Suiten zusammen) | mindestens 95 % | 96,43 % |
| hassfest, HACS-Validierung | gültig | bestanden |
| xenon | absolut B, Module A, Durchschnitt A | bestanden |
| CodeQL (security-and-quality) | keine neuen Meldungen | bestanden |
| Home Assistant Quality Scale | `quality_scale.yaml` | Gold; Platinum offen (`async-dependency`, `strict-typing`) |

Lokal am 2026-11-25 für 1.8.6 nachgeprüft: Ruff sauber, Xenon sauber (`--max-absolute B`), MyPy
mit den echten Home-Assistant-Typen sauber, 175 Unit-Tests bestanden (2 xfailed), 147
Home-Assistant-Tests bestanden, `node --check` sauber und `git diff --check` sauber. CI führt
zusätzlich Hassfest und HACS `validate` aus, beide grün für 1.8.5 (1.8.6 ausstehend).

Lokal nicht verfügbar: SonarQube, Semgrep, py-spy und Scalene. Ein Live-Cube-Test war am
2026-11-25 möglich: die Integration ist in HAOS geladen (Log-Level nach der Untersuchung jetzt
`WARNING`), und rohe `s:`-Telegramme wurden im Log beobachtet. Es zeigte, dass fünf Geräte falsche interne Raum-IDs in ihrer `C:`-Konfiguration
hatten, wodurch Sollwert-Befehle zwischen Räumen gekoppelt wurden. Das Korrigieren dieser IDs mit
`0x22` ist eine Cube-Konfigurationsänderung, kein Teil des Integrationscodes. Die Deutung von
RF-Flag `04` als Raumadresse in diesem Abschnitt wurde am 04.12.2026 korrigiert: Flag `04` wirkt als
Raumgruppenbefehl (Abschnitt 11).
**Historisch (2026-11-25):** Das beschreibt den Stand dieses Tages. Die Raumcode-Prüfung vom
2026-12-04 fand keine Abweichung (Abschnitt 12).

## 6. Entscheidungen und verworfene Optionen

- **Dauerhafte Verbindung:** verworfen (siehe 4).
- **Die Bibliothek als asynchronen Client neu schreiben:** strategische Option (Platinum
  `async-dependency`, Entfernen von Geräten zur Laufzeit); braucht Tests am echten Cube.
- **Link-Status-Diagnose eines Mitwirkenden (pull request #3):** in 1.4.0 veröffentlicht, nachdem
  die rebasierte Version in #17 und die Herkunfts-/Lizenzfrage geklärt waren; die aktuelle
  Diagnoseseite dokumentiert sie.
- **Moduswechsel in 1.8.3:** eine Zieltemperatur, `off`, `heat` und Temperatur-Presets senden
  alle einen kombinierten Befehl `MANUAL` + Sollwert. `off` ist `MANUAL` bei 4,5 °C; `heat`
  stellt den letzten echten Sollwert wieder her (Programmsollwert, sonst Komfort-Sollwert als
  Fallback). `set_target_temperature` allein lässt `AUTO` bestehen und das Programm überschreibt
  den Wert beim nächsten Poll.
- **Zwei Protokolle, ein lokaler Transport:** `B:/G:/J:/P:/O:/V:/W:` und `g:` gehören zum
  HTTP-Fernzugriffs-Proxy der MAX! Cloud (seit 2023-07-01 abgeschaltet) und werden hier
  bewusst nicht implementiert. `e:/d:` sind echte TCP-Befehle der Desktop-App, aber diese
  Integration nutzt sie nicht als Cloud-Transport. Hier spricht alles lokal über TCP/UDP mit dem Cube.

## 7. Offene Punkte

- Platinum-Regeln `async-dependency` und `strict-typing`.
- Die einmalige Wiederholung für ein Wochenprogramm projiziert die Funkkosten seiner Tage, nutzt
  aber weiterhin die Funkauslastung des letzten Polls; ein anderer Cube-Aufruf kann sie vor dem
  erneuten Versand erhöhen. Geringes Restrisiko.
- `split_l_entries` stoppt bei einem fehlerhaften Längenbyte ohne Resynchronisierung; der Rest
  dieser `L`-Nachricht wird verworfen. Dokumentiert und durch einen Test abgedeckt, nicht geändert (K2).
- Ein Tag mit 8..13 Schaltpunkten wird abgelehnt: ein Telegramm trägt sieben, und obwohl die
  ursprüngliche App ein zweites mit sechs und einem Flag in Byte 10 Bit 4 sendet, ist die
  Annahme dieses zweiten Telegramms durch den Cube nicht verifiziert. Die Änderung des
  Sieben-Punkte-Limits ist eine Aufgabe für die Hardwareverifizierung.
- Ein kurzer `L`-Eintrag lässt den Gerätemodus unbekannt; Home Assistant verlangt einen
  `hvac_mode`, daher meldet die Entität derzeit `AUTO`. Den letzten bekannten Modus zu halten
  würde die Automatisierungssemantik ändern und braucht eine Produktentscheidung.
- Teilfehler beim Schreiben mehrerer Sollwerte aus der Wochenplan-Karte markieren alle
  betroffenen Tage als geändert, sodass bereits bestätigte Sollwerte erneut geschrieben werden
  können. Eine Fehlerverfolgung pro Sollwert ist eine UI-Änderung, keine Funk-Sicherheitskorrektur.
- Pairing (`n:`/`N:`/`x:`) ist eine Produktentscheidung für 1.9.0 mit Admin-Schutz und Poll-Pause,
  kein Quickwin. Der Cloud-Fernzugriffs-Proxy und `e:`/`d:` als Cloud-Transport bleiben ausgeschlossen (siehe §6).

## 8. Geschlossen: P3-Rücklesung und die doppelte Lesung beim Setup (2026-11-25)

- **Korrektur der Zeilennummern:** `climate.py:407` ist `await self._set_mode(MAX_DEVICE_MODE_BOOST)`.
  Die Aktualisierungsaufrufe sind `climate.py:450` (Sollwert) und `:459` (Modus), beide
  `await self.coordinator.async_request_refresh()`.
- **Zweck der Rücklesung:** den Zustand von Home Assistant aktualisieren, nicht das Funktelegramm
  bestätigen. Kein Codepfad vergleicht den rückgelesenen Wert mit dem angeforderten oder bricht
  bei einer Abweichung ab. Die Hardwaremessung in §4 zeigt warum: am echten Cube erscheint der
  neue Sollwert erst nach einigen Sekunden in der Lesung, sodass eine sofortige Lesung den alten
  Wert melden kann, ohne dass das Schreiben fehlgeschlagen ist. Es als Bestätigung zu behandeln
  wäre falsch; es wurde keine Änderung vorgenommen.
- **Doppelte Setup-Lesung:** durch Code und durch Home Assistant Core 2025.3 bestätigt (§2). Es
  ist eine vollständige Lesung im Konstruktor der Bibliothek plus eine im ersten Poll. Die Kosten
  sind einmalig; die Korrektheit ist nicht betroffen. Das Überspringen der zweiten Lesung würde
  Änderungen an `_connect`, der Identitätsprüfung und der Aktualität der Funkauslastung für eine
  einmalige Ersparnis erfordern — verworfen als riskantere Änderung als die Kosten, die sie einspart.
- **Verifizierung:** der Regressionstest `tests_ha/test_integration.py` zählt eine Konstruktion
  und zwei Lesungen nach dem Setup sowie eine weitere nach einer Aktualisierung. Der Hinweis auf
  lokale HA-Tests galt nur für die reine Unit-Test-Umgebung; mit lokal installiertem HA
  (2026.10.4) laufen alle `tests_ha`-Tests. CI führt `tests_ha` gegen HA 2025.3 und 2026.2 aus.

## 9. Geschlossen: Schutz gegen unveränderte Werte mit veraltetem Cache (2026-11-25)

- **Live-Beobachtung:** nach einem `climate.set_temperature` wurde der neue Sollwert in HA erst
  beim nächsten 60-s-Poll sichtbar. Eine zweite, abweichende Anfrage innerhalb dieses Fensters
  konnte vom Schutz gegen unveränderte Werte verworfen werden: Er verglich die Anfrage mit dem
  Snapshot des letzten Polls, der noch den alten Wert enthielt. Dasselbe galt für `_set_mode`,
  nachdem ein Sollwert `MANUAL` im kombinierten Telegramm gesendet hatte.
- **Korrektur:** das Thermostat merkt sich den letzten gesendeten Temperatur- und Moduswert, bis
  ein Coordinator-Update den Snapshot ersetzt. Sowohl der Temperatur- als auch der Modus-Schutz
  vergleichen zuerst mit diesem ausstehenden Wert; der Snapshot wird nur verwendet, wenn nichts
  aussteht. Der ausstehende Temperaturwert wird auch für den gemeldeten Sollwert genutzt, sodass
  die UI sofort einen Sollwert zeigt, statt auf den Poll zu warten.
- **Funkkosten:** im Normalbetrieb unverändert. Das Wiederholen einer identischen Anfrage wird
  weiterhin unterdrückt, und es wird kein zusätzliches Telegramm gesendet, solange der Aufrufer
  nicht tatsächlich einen anderen Wert anfordert.
- **Verifizierung:** zwei Regressionstests in `tests_ha/test_climate_temperature.py` mocken
  `async_request_refresh`, um den fehlenden Poll zu simulieren; beide schlugen vor der Korrektur
  fehl und bestehen danach.

## 10. Beobachtbarkeit und Qualitäts-Gates (27.11.2026)

- **Telegramm-Korrelation (P1-1):** `telegram_log.py` zeichnet gesendete Telegramme auf und
  korreliert sie mit `L:`-Antworten und der `S:`-Antwort des Cube. Das dokumentierte Format ist
  `S:<Funkauslastung hex>,<Ergebnis>,<freie Plätze hex>`; `Ergebnis = 1` bedeutet, dass der Cube
  einen Befehl verworfen hat; es wird eine Warnung geloggt. Funkauslastung, freie Plätze sowie
  lokal ausstehende/verworfene Zähler erscheinen in den Diagnose-Sensoren und im redaktierten
  Diagnose-Download. Das Protokoll kennt keine Warteschlangenlänge; der irreführende Sensor
  „Wartende Funkaufträge" wurde in 1.9.1 entfernt. Das ist reine Beobachtung: die Ursache des live
  beobachteten Sollwert-Übersprechens ist weiterhin unbekannt, daher **mindestens 60 s Abstand
  zwischen Raumänderungen**.
- **Aktionen (P1-3):** integrationsweite Aktionen werden aus `services.py` über
  `async_setup_services` registriert, mit `CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)`.
  `get_schedule`/`set_schedule` nutzen ab HA 2025.10 den offiziellen Entity-Service-Helper und auf
  der deklarierten Mindestversion 2025.3 den Plattformweg, sodass keine Aktion doppelt registriert
  wird. Der Neustart ist eine Admin-Aktion und verwendet die vom Cube gelesene Seriennummer, nie
  ein Eingabefeld.
- **Gates (P1-4):** der kombinierte Lauf verlangt weiterhin 95 % insgesamt;
  `scripts/check_coverage.py` wendet die Grenze pro Modul an (zwei Socket-/Hardware-Module sind im
  Skript begründet ausgenommen). `mypy --strict --follow-imports=skip` läuft in CI auf die
  reinen Logikmodule. Die Diagnostics werden in `tests_ha/test_diagnostics.py` Schlüssel für
  Schlüssel geprüft, `tests/test_release_consistency.py` prüft Manifest-/Changelog-Version,
  DE/EN-Links und Übersetzungsparität.
- **Test-Framework (P2-1):** `pytest-homeassistant` ersetzt das defekte
  `pytest-homeassistant-custom-component`; der dauerhaft rote HA-2025.3-Job prüft jetzt die reine
  Logik auf der ältesten unterstützten Python-Version.
- **Parser und Reconnect (P2-3/P2-4):** der `M:`-Index wird geprüft, nur eine vollständige
  Nachricht ersetzt die gemerkte Konfiguration, und `L:`-Einträge bleiben innerhalb ihres
  Längenbytes. Ein fehlgeschlagener Verbindungsaufbau wird mit gedeckeltem Backoff gedrosselt und
  in den Diagnostics erfasst.
- **Async-Client (P2-2):** `async_client.py` ist ein typisierter asyncio-Baustein mit
  Zeilenframing, Timeouts, Serialisierung und cancellingsicherem Lock; er hat Strict-MyPy und
  Unit-Tests, ist aber **noch nicht in den Coordinator verdrahtet**. `async-dependency` bleibt
  daher `todo`.
- **Runbook (P2-5):** `RUNBOOK.md` beschreibt den `C:`↔`M:`-Vergleich und die 60-s-Regel. Die
  `0x22`-Korrektur wurde einmal beobachtet; ihre Stabilität ist unverifiziert.

## 11. Steuerungsverhalten: Raumverbünde, Übersprechen und Rücklesung (gemessen 04.12.2026)

Methode: Messung am 04.12.2026 in Büro und Wohnzimmer. Jeder Befehl wurde danach auf den
Ausgangswert zurückgesetzt, anschließend wurde der Endstand geprüft. Die Werte stammen aus dem
regulären Poll des Cube und aus den Entitäten der Integration.

- **Raumverbünde bestätigt (hohe Konfidenz, mehrfach gemessen):** Büro-Heizkörper-Thermostat und
  Büro-Wandthermostat folgen einander nach 1 bis 3 min beim Sollwert. Die Wohnzimmer-Thermostate
  (WZ links, WZ rechts) und das Wohnzimmer-Wandthermostat folgen einander ebenso.
- **Übersprechen über Raumgrenzen (mittlere Konfidenz; drei Fälle, eine Messreihe, beide Richtungen):**
  ein Büro-Befehl 19 → 19,5 °C brachte den Schlafzimmer-Thermostat nach ca. 2 min von 19 auf 19,5 °C;
  nach der Rücksetzung stand er wieder auf 19 °C. Ein Wohnzimmer-Befehl (WZ links) 21 → 21,5 °C brachte
  den Büro-Thermostat nach ca. 3 min auf 21,5 °C; nach der Rücksetzung stand er wieder auf 21 °C. Das
  Büro-Wandthermostat blieb in beiden Fällen auf seinem Sollwert.
- **Istwert hinkt dem Sollwertbefehl nach (hohe Konfidenz, mehrfach gemessen):** nach einem
  Sollwertbefehl liefern die Heizkörper-Thermostate zunächst keinen Istwert (null) und erst 1 bis 3 min
  später einen Wert. Das Wandthermostat und das Kinderzimmer-Thermostat melden ohne Befehl einen Istwert.
  Das bestätigt die bestehende Dokumentation in Abschnitt 4 und der Protokollspezifikation.
- **HYPOTHESE (für den heutigen Stand widerlegt, Abschnitt 12):** das Übersprechen könnte von
  inkonsistenten Raumcodes zwischen der `C:`-Konfiguration des Cube und seiner `M:`-Raumliste stammen
  (siehe Abschnitt 5, 25.11.2026). Die Prüfung vom 04.12.2026 fand keine Abweichung; die Ursache liegt
  daher heute nicht hier. Die Integration stellt die Raumzuordnung nicht als Attribut bereit; daher ist
  das aus Home Assistant nicht prüfbar.

- **Adressierungs-Flag (Kandidat für die Korrektur, mittlere Konfidenz):** bis 1.9.7 sendete der
  Sollwertbefehl RF-Flag `04`. Am 04.12.2026 verstellte dieses Flag in mehreren Versuchen Thermostate
  anderer Räume (2 bis 4 min später), was zu einem Raumgruppenbefehl passt. Der Befehl nutzt jetzt
  Flag `00`, das nur das einzelne Gerät adressiert. Raum-ID und Modus-Anteil bleiben im Wert: `MANUAL`
  (1 << 6) muss bleiben, weil ein Test mit Modus 0 das Gerät auf Automatik gesetzt hat. Der Beleg ist
  klein: zwei Befehle mit Flag `00` (Büro auf 17 °C, Schlafzimmer auf 19,5 °C). Der Cube nahm beide an,
  das Zielgerät übernahm den Wert, und kein anderer Raum änderte seinen Sollwert in 6 min nach der
  Wiederverbindung. Das ist ein Kandidat, keine belegte Korrektur; vor einer Bewertung als gelöst ist
  eine längere Messreihe nötig.

Praktische Folge: die 60-s-Regel zwischen Raumänderungen beibehalten und bis zu ca. 3 min Wartezeit
einplanen, bis ein Sollwert oder Istwert in Home Assistant bestätigt ist.

## 12. Raumcode-Prüfung: `C:` gegen `M:` (04.12.2026)

Methode: nur lesend, eine kurze Verbindung zum Cube (`<cube-ip>`, TCP 62910). Der Cube sendet seinen
Zustand beim Verbindungsaufbau (`H:`, `M:`, je ein `C:` pro Gerät, `L:`); die Prüfung sendete keine
Befehle. Byte 5 der dekodierten `C:`-Nutzlast jedes Geräts (Raumcode) wurde mit den Raum-IDs der
`M:`-Liste verglichen. Die Verbindung wurde danach geschlossen; vor jeder weiteren Verbindung lagen
mindestens 30 s. Der Byte-Offset stammt aus dem Skript der Prüfung; die Protokollspezifikation
dokumentiert ihn noch nicht.

Ergebnis: **0 Abweichungen bei den 9 Heizkörper- und Wandthermostaten.** Jeder Raumcode in `C:` stimmt
mit einer Raum-ID in `M:` überein.

- **Hypothese H1 (Raumcode-Abweichung als Ursache des Übersprechens) ist für den Stand vom
  04.12.2026 widerlegt.** Der Befund aus Abschnitt 5 (fünf von neun Geräten, 25.11.2026) ist
  historisch. Er bleibt im Verlauf erhalten, weil die Korrekturgeschichte wichtig ist, gilt aber nicht
  mehr als aktueller Stand.
- **Das Übersprechen bleibt beobachtet, seine Ursache ist offen** (drei Fälle am 04.12.2026, Abschnitt 11).
  Noch nicht geprüfte Erklärungen: gerätseitige Raumzugehörigkeit, die im Protokoll nicht sichtbar ist,
  Routing im Cube oder zeitgleich erfolgte Wochenprogramm-Wechsel. Der Vergleich `C:`/`M:` kann diese
  nicht voneinander trennen.
- Die Methode ist reproduzierbar und nicht-invasiv. Sie ist Schritt für Schritt in `RUNBOOK.md` beschrieben.

## 13. Ereignisse mit Verlust des Funkstatus (beobachtet 04.12.2026 und 05.12.2026)

Beobachtungen aus drei Läufen, je ein Ereignis pro Lauf (hier stehen keine Adressen oder Seriennummern):

- Bei jedem Ereignis verloren alle Heizkörperthermostate ihren Funkstatus im selben Abruf: das
  `initialized`-Bit war gelöscht, die Roh-Flags lauteten `0000`.
- Die Integration zeigte die Thermostate danach als nicht initialisiert. Der Cube meldete sie im
  Automatikmodus mit einem Sollwert von 0 °C.
- In den drei Läufen antwortete der Cube danach zwischen 7 und 42 Minuten lang nicht.
- Die Ursache im Cube ist unbekannt. Andere Erklärungen wurden nicht geprüft. Die Integration liest die
  Bits so, wie `linkstatus.py` das Layout beschreibt (`MAX-CUBE-PROTOCOL-SPECIFICATION.md`, Abschnitt
  „Flags1/flags2“).

Verhalten der Integration (seit 1.9.10):

- **Erkennung** (`linkstatus.LinkLossWatch`): jeder Abruf wird mit dem vorherigen verglichen. Ein Ereignis
  beginnt, wenn im selben Abruf mindestens drei Geräte ihr `initialized`-Bit verlieren oder wenn jedes
  Gerät, das Flags sendet, `0000` liest. Es gibt eine Warnung ins Log und zeigt den Reparaturhinweis
  `link_status_lost`. Das Ereignis endet, wenn alle betroffenen Geräte wieder `initialized` melden; dann
  verschwindet der Hinweis.
- **Keine automatische Aktion.** Die Integration schreibt keinen Sollwert und sendet keinen Neustart.
  Ein automatisches Wiederherstellen der Sollwerte ist eine eigene Entscheidung und in dieser Änderung
  nicht getroffen.
- **Automatikmodus.** Die Zieltemperatur der Entität ist der Sollwert des Wochenprogramms für die
  aktuelle Zeit, nicht der 0 °C des Cube. Ohne Programm wird kein Ziel angezeigt. Das Attribut
  `scheduled_temperature` bleibt unverändert.
- **Regressionstests.** Der Fake-Cube (`tests/fake_cube.py`) bildet Flag `00` (ein Gerät, Bytes 6 bis 8)
  und Flag `04` (Raumgruppe, Raum-ID in Byte 9) ab. `tests/test_fake_cube.py` prüft, dass ein Einzelbefehl
  die übrigen Thermostate seines Raums unverändert lässt und ein Gruppenbefehl alle Thermostate seines
  Raums, aber keine eines anderen Raums erreicht. Das Modusbit (Wert = 2 × Temperatur + 64) ist für
  mehrere Temperaturen getestet.

Offene Punkte:

- Die Ursache im Cube. Warnung und Reparaturhinweis machen die nächsten Ereignisse zählbar.
- Ob die Ereignisse wiederkehren und wie oft. Der Hinweis erscheint in Home Assistant, die Warnung im Log.
- Ob ein automatisches Wiederherstellen der Sollwerte sinnvoll ist. Solange die Ursache unbekannt ist,
  nicht.

## 14. Identitätsprüfungen für Discovery und Reboot-Button (1.9.11)

- **Discovery-Kandidaten werden geprüft.** Broadcast-Antworten sind nicht authentifiziert. Jeder Kandidat aus
  dem eigenen Scan der Integration oder aus DHCP verbindet sich einmal und muss die angekündigte
  Seriennummer melden. Bei Abweichung bricht der Flow mit `wrong_cube` ab, ohne Antwort mit
  `cannot_connect`. Für eine ungeprüfte Seriennummer entsteht kein Eintrag und kein Bestätigungsformular.
  Die Regel gilt seit 1.9.9 (Issue #67, geschlossen durch #68); die Tests in `tests_ha/test_identity.py`
  decken unbekannte, passende Seriennummer und den Fehlerpfad ab.
- **Der Reboot-Button braucht eine gültige Seriennummer.** Das Reboot-Datagramm enthält die Seriennummer. Der
  Button wird nur angelegt, wenn der Cube eine meldet, die `discovery.is_valid_serial` besteht. Sonst entsteht
  kein Button (`tests_ha/test_integration.py`).

## 15. Gespeicherte Räume und Geräte, wenn der Cube keine M-Zeile sendet (1.9.11)

- Jede Verbindung beginnt mit einer `H:`-Zeile. Enthält dieser Abruf keine `M:`-Zeile, wendet die Integration
  die gespeicherte M-Konfiguration (`last_m_message`) an, bevor sie `C:` und `L:` liest. Bisher wurde die
  gespeicherte Konfiguration nur genutzt, wenn eine `M:`-Zeile leer oder unlesbar war. Ein Cube ohne jede
  `M:`-Zeile zeigte daher keine Geräte.
- Die Prüfung läuft einmal pro Verbindung. Eine dauerhafte Verbindung sendet bei jedem Abruf nur `L:`, daher
  wird die Geräteliste im Normalbetrieb nicht neu aufgebaut. `m_message_missing` wird wie bei einer leeren
  Zeile gesetzt.
- Regressionstests in `tests/test_m_message.py`: Eine Verbindung ohne M-Zeile stellt die gespeicherten Geräte
  wieder her, und Abrufe ohne M-Zeile auf einer dauerhaften Verbindung lassen die Geräteliste unverändert. Beide
  nutzen einen synthetischen Cube ohne Hardware.

## 16. Programmwiederholung und leere `L`-Antworten während eines Ereignisses mit Verlust des Funkstatus (1.9.12)

- **Sperre der Wiederholung.** Die eine automatische Wiederholung eines Programms, das der Cube weiter als alt
  anzeigt (siehe `coordinator._async_verify_schedule`), entfällt, solange ein Ereignis mit Verlust des
  Funkstatus aktiv ist (Abschnitt 13), und wenn der letzte Abruf fehlschlug. Der Verzicht wird auf Debug-Ebene
  protokolliert und gibt keine Warnung aus. Manuelle Befehle, auch der Frostschutz, sind nicht gesperrt.
  Außerhalb eines Ereignisses bleibt die Wiederholung unverändert.
- **Zähler für leere `L`-Antworten.** Eine `L:`-Meldung ohne Geräteeintrag erhöht `empty_l_messages`;
  `last_empty_l_at` hält den Zeitpunkt der letzten fest. Die Diagnose zeigt beides unter `cube`. Nicht
  dekodierbare Eingaben werden nicht gezählt. Der Zähler beobachtet nur; die Verarbeitung bleibt unverändert.
- **Grenzen der Beobachtung.** Leere Antworten kurz vor Ereignissen wurden in einer kleinen Stichprobe nachträglich
  beobachtet. Das ist als Vorläufer noch nicht bestätigt. Der Zähler dient dazu, dies an mehr Ereignissen zu prüfen.
- Regressionstests: `tests/test_linkstatus.py` (Zähler), `tests_ha/test_integration.py` (Sperre während eines
  Ereignisses und nach einem fehlgeschlagenen Abruf; die normale Wiederholung deckt der bestehende Test ab),
  `tests_ha/test_diagnostics.py` (Zähler im Bericht).

## 17. Verifikation des Befunds „leere `M:`-Zeile“ (18.12.2026, Release 1.9.13)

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
- **Live-Rücklesung (18.12.2026):** HACS meldet `installed_version=v1.9.13`, `available_version=v1.9.13`,
  kein ausstehendes Upgrade. Der Integrations-Config-Entry ist `loaded`. `maxcube_local.reconnect` war
  erfolgreich und nach einem Pollintervall erschien kein neuer Cube-Timeout. Eine wiederholte rein
  lesende TCP-Sonde meldete weiterhin `complete=True`, `metadataBlocks=0`, `rooms=0`, `devices=0` mit
  Firmware 275. Das ist eine dauerhafte Cube-seitige fehlende M-Geräteliste, kein HACS- oder Parserfehler.
  Das erste vollständige Recovery ist ein Neu-Pairing über die MAX!-Software; die Integration kann die
  Geräte nicht selbst neu anlegen.

<details>
<summary>English version</summary>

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

</details>

## 18. Releasegremium 1.9.13 (18.12.2026)

- **Integrationtechnik: APPROVE.** Keine zusätzliche Laufzeitänderung am Protokoll nötig: `last_m_message`,
  `parse_m_message` und die Persistenz im Coordinator verwenden die gemerkte Konfiguration bereits bei
  leeren oder fehlenden M-Zeilen. Das Paket 1.9.13 aktualisiert Manifest, zweisprachigen Changelog und Nachweise.
- **Live-/HAOS-Reife: APPROVE mit lokalen Belegen.** Der physische Cube wurde rein lesend geprüft; das
  Bare-M:-Verhalten ist durch 249 Pure-Tests plus 2 xfailed abgedeckt. Eine Live-Installation von 1.9.13
  wird nicht behauptet, da in diesem Release keine zusätzliche Laufzeitänderung enthalten ist.
- **Security-/API-Reife: APPROVE.** Keine Zugangsdaten, Netzwerk-Schreibbefehle, Pairing- oder Reset-Befehle;
  der persistierte M-Payload bleibt lokal, die redigierte Diagnose bleibt unverändert.
- **Gesamtschaubild: APPROVE.** Der Fehler aus Issue 78 ist seit 1.9.11 behoben und wird durch Manifest,
  Dokumentation und Tests von 1.9.13 abgesichert. Bleibt die Cube-Konfiguration dauerhaft verloren, braucht
  sie ein neues Pairing; die Integration kann die Geräte nicht selbst neu anlernen.

## 19. C/L-Wiederherstellungs-Fallback 1.9.14 (18.12.2026)

- **Fakt:** Eine gültige M-Konfiguration bleibt maßgeblich. Bei leerem, unlesbarem oder fehlendem M kann die
  Integration aus C-/L-Einträgen konservative Geräteobjekte erzeugen und Livewerte anhängen. Eine vollständige
  M-Nachricht ersetzt generische Namen und Raumhinweise und bleibt autoritativ.
- **Fakt:** Live-Rücklesung zeigte keine M-Blöcke und keine L-Einträge. Der C/L-Fallback kann Geräte nur
  wiederherstellen, wenn C/L weiterhin Adressen und Statusdaten liefern; er kann einen Cube nicht neu paaren.
- **Integration:** Generische Fallback-Geräte ersetzen keine M-Paarungsdaten. Die Registry-Bereinigung bleibt
  gesperrt, bis eine vollständige, stabile M-Liste einläuft.
- **Security:** Kein Reset-, Pairing-, Lösch- oder Metadaten-Schreibbefehl wird eingeführt. Keine private Adresse
  oder Seriennummer wird in Dokumentation oder Diagnostics ausgegeben.
- **Release-Gate:** 1.9.14 benötigt vollständige Unit-/HA-Tests, HACS/Hassfest/CodeQL, denselben Live-Readback
  und ein Releasegremium. Das Live-Neu-Pairing bleibt offen, bis der Cube wieder eine vollständige M-Liste sendet.

## 20. Semantische M-Prüfung und Rahmenreihenfolge (19.12.2026)

- **Fakt:** Ein gültiges Base64-Payload reicht nicht für eine vollständige M-Konfiguration. Ein Payload mit
  0 Räumen oder 0 Geräten wird semantisch als leer behandelt und hält `m_message_missing=True` aktiv.
- **Fakt:** M wird in einem gebündelten Verbindungszustand vor C/L ausgewertet, unabhängig von der tatsächlichen
  Rahmenreihenfolge. Bei C-vor-M kann C direkt konservative Geräte aus den bereits empfangenen Hinweisen erzeugen. Nach der Vorverarbeitung wird M nicht ein zweites Mal dispatched.
- **Namens-Cache:** Vollständige M-Namen werden serialgebunden zwischengespeichert. Bei späterem M/C/L-Fallback wird der gespeicherte oder vom Nutzer gewählte Name statt eines nur aus der RF-Adresse gebildeten Namens verwendet. Explizite Home-Assistant-Nutzernamen haben Vorrang. Eine Live-Prüfung stellte die Originalnamen für neun konfigurierte Heiz-/Wandthermostate über Serial-/RF-Zuordnung wieder her; öffentliche Dokumentation nennt keine privaten Serien oder persönlichen Namen.
- **Cache:** Ein semantisch ungültiges gespeichertes M-Payload wird nicht als gemerkte Metadaten behalten; der Coordinator löscht es und erlaubt einer späteren vollständigen M-Nachricht, es zu ersetzen.
- **Verifikation:** 259 Pure-Tests bestanden, 2 xfailed; 168 echte Home-Assistant-Integrationstests bestanden;
  Ruff bestanden; ein Live-HAOS-Reconnect nach Core-Neustart behielt 9 MAX!-Climate-Entities verfügbar.

## 22. Live-M/C/L-Fix 1.9.17 (2027-01-01)

- **Ursache:** Der M-Semantikprüfer verlangte `pos == len(data)`. Reale V2-Payloads hängen nach vollständigen Raum-/Geräteeinträgen ein Daylight-Saving-Byte an. Der Prüfer markierte deshalb vollständige Live-M-Layouts fälschlich fehlend und erzeugte nur C/L-Fallback-Geräte.
- **Fix:** Für V2 genau ein abschließendes Daylight-Saving-Byte akzeptieren; mehrere Tail-Bytes und V1-Abweichungen strikt ablehnen.
- **Regression:** Synthetic-V2-/Parser-Test für Tail und Extra-Tail; vollständige M-/C/L-Suite grün.
- **Live-Beleg:** Eine Live-`MaxCubeWithStatus`-Verbindung meldete `m_message_missing=False`, 536 Base64-M-Zeichen, 6 Räume und 9 Geräte.
- **Nutzerwirkung:** Der Gerätelisten-Reparaturhinweis kann nach einer gültigen M/C/L-Abfrage verschwinden.

## 21. Release-Gate-Status 1.9.14–1.9.16 (geprüft 2026-12-20)

- **Veröffentlichter Stand (rein lesender GitHub-Readback 2026-12-20):** `main` und Release-Tag sind `v1.9.16` (19.12.); das Manifest nennt `1.9.16`. Das Changelog dokumentiert die Testevidenz für 1.9.14, 1.9.15 und 1.9.16 (zuletzt: 259 Pure-Tests bestanden, 2 xfailed; 168 Home-Assistant-Integrationstests bestanden; Ruff und Mypy grün).
- **Live-/HAOS-Evidenz:** Der datierte HACS-/Entry-Readback vom 18.12. gilt für `v1.9.13`. Für `v1.9.14`, `v1.9.15` und `v1.9.16` liegt hier kein frischer datierter Readback vor. Status: `unbelegt` — weder grün noch als Regression behauptet.
- **Gremium:** Ein Vier-Perspektiven-Eintrag existiert für 1.9.13 und den 1.9.14-Entwurf. Für 1.9.15 und 1.9.16 wurde keiner gefunden. Ein fehlendes Review ist keine Freigabe.
- **Integrationstechnik:** `quality_scale: gold`; die Platinum-Regeln (`async-dependency`, `strict-typing`) bleiben dokumentiert offen. Dieser Abschnitt ändert kein Laufzeitverhalten.
- **Security/API:** Keine Zugangsdaten oder Cloud-Konto; Diagnostics schwärzen Kennungen und hashen Telegramme. `.gitignore` wurde am 2026-12-20 präventiv um Secret-Muster ergänzt (`.env`, `*.pem`, `*.key`, `secrets.*`); nichts wurde entfernt oder rotiert. Das MAX!-Protokoll selbst bleibt unauthentifiziert.
- **Release-Empfehlung:** Neue Tags/Releases zurückhalten, bis ein datierter Live-Readback und ein Vier-Perspektiven-Gremiumseintrag für den Kandidaten vorliegen. Bestehende veröffentlichte Releases werden nicht infrage gestellt; ein Rollback-Bedarf ist nicht belegt.
- **Hardwarepunkt:** Issue #78 (fehlende vollständige `M:`-Struktur) wurde am 2026-12-22 geschlossen (GitHub-Readback 2027-01-01). C/L-Fallback und Namens-Cache bleiben konservativ; sie rekonstruieren keine verlorenen Pairing-Daten. Ein neuer öffentlicher Kommentar benötigt ausdrückliche Freigabe.

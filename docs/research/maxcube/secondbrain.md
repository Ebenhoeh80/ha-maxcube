# SecondBrain-Recherche: Qualitätspotenzial `ha-maxcube`

**Stand:** 2026-11-27. **Zweck:** Erkenntnisse aus dem SecondBrain (plus den lokalen Quellen, auf die das Wiki verweist) auf die HA-Integration `ha-maxcube` anwenden. **Rein lesend:** Wiki, `raw/` und Code wurden nicht verändert; einzige Schreibaktion ist diese Datei. `DigitalesLeben` wurde nicht geöffnet. Keine Tokens, Zugangsdaten oder Live-Änderungen.

**Evidenzregeln:** Jede Aussage trägt einen Wikilink und/oder einen absoluten Pfad mit Zeilennummer. Nicht Belegtes steht ausdrücklich als `(unbelegt)` oder `(unbelegt im Wiki)`. Live-Funde aus Nutzerangaben werden nicht mit Code-Belegen gleichgesetzt. Die 26 Regeln zitieren die lokale Vorlage der Wiki-Quelle, weil dort die Zeilennummern stehen: `[workspace]\app-maxcube\docs\ha-maxcube-erkenntnisse.md:445-506` (Wiki-Seite: [[quellen/app-maxcube-ha-maxcube-erkenntnisse]]).

---

## 1. Priorisierte Erkenntnisse (höchster Nutzen für `ha-maxcube` zuerst)

**P1 – Der „No-Change-Guard" musste gegen den eigenen Poll-Cache verteidigt werden; das ist der wertvollste Qualitätsfall.**
- Der Guard verglich bis v1.8.5 nur mit dem bis zu 60 s alten Poll-Snapshot; ein zweiter, abweichender Befehl wurde unterdrückt. Fix in v1.8.6: zuletzt gesendeter Sollwert/Modus wird bis zum nächsten Poll vorgemerkt; zwei Regressionstests waren vor dem Fix rot (`[workspace]\SecondBrain\wiki\fragen\2026-11-25-ha-maxcube-sollwerte-hvac-action-gruppenadressen.md:29-31`; Code: `[workspace]\ha-maxcube\custom_components\maxcube_local\climate.py:170-175,448-457,470-473`; `[workspace]\ha-maxcube\custom_components\maxcube_local\climate.py:181-184` löscht die `_pending`-Werte erst beim Poll). Stand 25.11.2026 ~14:08: v1.8.6 per HACS live, Manifest 1.8.6, 0 Repairs, 26 Polls ohne Fehler, 147 HA-Tests und 175 Unit-Tests grün (`[workspace]\SecondBrain\wiki\projekte\ha-maxcube.md:15,34`; [[fragen/2026-11-25-ha-maxcube-sollwerte-hvac-action-gruppenadressen]]).
- **Daraus abgeleitete Regel:** Bei allen schreibenden Entitäten „letzter gesendeter Wert" und „letzter gelesener Wert" getrennt halten. Ein bloßes `async_request_refresh()` ist **keine** Hardwarebestätigung: Kein Codepfad vergleicht den gelesenen Wert mit dem angeforderten oder meldet Abweichungen; der Hardwareversuch 17,0 → 17,5 °C brauchte +4,1 s (`[workspace]\SecondBrain\wiki\fragen\2026-11-25-maxcube-readback-und-setup-read.md:15-16`; `[workspace]\SecondBrain\wiki\projekte\ha-maxcube.md:70-73`; P3 ist geschlossen).

**P1 – Die Cube-Warteschlange ist die eigentliche Restgefahr, nicht die Sollwert-Logik.**
- Ein fehladressiertes Diagnosetelegramm mit RF-Flag `00` wurde sofort quittiert, aber als 0,0 °C/AUTO an alle Geräte ausgeliefert und um 12:07 und 12:26 aus der Warteschlange wiederholt; alte Befehle wirkten bis 12:34 (`[workspace]\SecondBrain\wiki\fragen\2026-11-25-ha-maxcube-sollwerte-hvac-action-gruppenadressen.md:19`; `(unbelegt im Wiki)`).
- Nach dem HA-Neustart 13:44–13:47 wechselten sechs von neun Sollwerten auf Fremdwerte; sechs Raumbefehle im 15-s-Abstand führten erneut zu Übersprechen, ein einzelner Befehl dagegen nicht. **Arbeitshypothese (unbelegt):** schnelle Folgen belasten die Warteschlange. Praktische Lehre bis zur Klärung: Mehrraum-Änderungen mit mindestens 60 s Abstand und Poll-Kontrolle dazwischen (dieselbe Datei `:32-34,47`). Kein Codepfad in 1.8.6 korrigiert das automatisch; die Ursache bleibt offen (`[workspace]\SecondBrain\wiki\projekte\ha-maxcube.md:133-136`).

**P1 – Falsche geräteinterne Raumcodes sind eine Konfigurations-, keine Code-Schuld.**
- Fünf von neun Geräten hatten abweichende `C:`-Raumcodes; Gruppenbefehle mit RF-Flag `04` stellten falsche Zimmer mit. Korrektur per `0x22`, danach alle neun C-Räume konsistent mit der `M:`-Liste (`[workspace]\SecondBrain\wiki\fragen\2026-11-25-ha-maxcube-sollwerte-hvac-action-gruppenadressen.md:18,23-27`; `(unbelegt im Wiki)`). Die Integration liest die Raum-ID korrekt aus `M:` und behält Gruppenadressierung bewusst bei (drei WZ-Geräte, ein Telegramm spart Funkbudget; dieselbe Datei `:23`; `[workspace]\SecondBrain\wiki\projekte\ha-maxcube.md:59`). **Offen:** Stabilität der `0x22`-Korrektur nach Cube-Neustart/Programmwechsel (`[workspace]\SecondBrain\wiki\projekte\ha-maxcube.md:135`; [[fragen/2026-11-25-ha-maxcube-sollwerte-hvac-action-gruppenadressen]]).

**P1 – Funkbudget und Verification sind vorbildlich umgesetzt; die Messgröße ist noch umstritten.**
- 90-%-Grenze (`MAX_DUTY_CYCLE_FOR_WRITING = 90`) und 300-s-Verifikation (`SCHEDULE_VERIFY_DELAY = 300`) stehen im Code (`[workspace]\ha-maxcube\custom_components\maxcube_local\const.py:21,24`); `check_radio_budget` projiziert Telegrammkosten und lehnt ab (`...\schedule.py:239-249`); abweichende Tage werden nach der Prüfung **einmal** neu gesendet, danach nur gewarnt (`...\coordinator.py:647-679`; Question 55 in `[workspace]\SecondBrain\wiki\konzepte\offene-fragen.md:98`). v1.8.4 nahm auch Temperatur-/Modus-Befehle in den Guard auf; unveränderte Werte senden kein Telegramm (Benchmark 4 % → 21 % Duty; `[workspace]\SecondBrain\wiki\projekte\ha-maxcube.md:47`).
- **Offener Widerspruch (Q58):** 2,1–2,5 % je Telegramm (Sitzung) gegen ca. 2,8 % (Gedächtnis), dritte Messung rechnerisch ~2,7 %; Bouni erklärt den stündlichen Abbau (1 %/h = 36 s), nicht die Differenz (`[workspace]\SecondBrain\wiki\konzepte\offene-fragen.md:101`; [[quellen/app-maxcube-protokoll-referenzen]] `:25-26`).

**P2 – Single-Client-Disziplin ist der richtige Architekturkern und muss gegen Port-Blockade gehärtet bleiben.**
- Der Cube nimmt nur **eine** TCP-Verbindung an; während der Hersteller-App waren HA-Entitäten ab 10:26:19 unavailable (`[workspace]\SecondBrain\wiki\konzepte\max-cube-protokoll.md:24`; [[quellen/gedaechtnis-ha-maxcube-technik]] `:15`). Ein dedizierter Ein-Thread-Worker serialisiert Poll, Command, Snapshot und Disconnect und ersetzte das `asyncio.Lock`, weil ein gecancelter Task die Sperre freigab, während der Executor noch am Port hing (`[workspace]\SecondBrain\wiki\projekte\ha-maxcube.md:85`; Code `...\coordinator.py:109,715-723`; Shutdown idempotent `...\coordinator.py:615-645`; [[fragen/2026-11-25-maxcube-readback-und-setup-read]]).
- **Offen:** Der Cube nahm nach Pairing-/Metadatensitzungen mehrfach Port 62910 nicht mehr an (Ping/UDP OK), Stromneustart oder Wartezeit half; Ursache `(unbelegt)` (`[workspace]\SecondBrain\wiki\konzepte\max-cube-protokoll.md:68`). Regel 24 fordert genau dafür Timeout/Reconnect im C#-Client (`...\app-maxcube\docs\ha-maxcube-erkenntnisse.md:502-503`) — für `ha-maxcube` bleibt es ein Beobachtungsauftrag, kein bestätigter Bug.

**P2 – Status-/Batterie-Semantik ist bereits richtig, aber nicht autoritativ.**
- `Error` (bits1 Bit 3) ist das brauchbare Signal, `Link_Error` wird ignoriert, „zuletzt gehört" ist wertlos; Batterie-Flag flackert und wird 15 Minuten gehalten (`[workspace]\SecondBrain\wiki\konzepte\max-cube-protokoll.md:44-46`; `...\health.py:17,23-25,71,94`; Regel 10/11 in `...\app-maxcube\docs\ha-maxcube-erkenntnisse.md:468-471`). Stale nach 6 h und Funkhinweis mit 90/80-%-Hysterese über 600 s sind umgesetzt (`[workspace]\SecondBrain\wiki\quellen\app-maxcube-ha-maxcube-erkenntnisse.md` Abschnitt 10; `...\const.py:21`; `...\health.py:23-25`). v1.8.5 entfernte das erfundene `IDLE` bei fehlendem `valve_position` (`[workspace]\SecondBrain\wiki\projekte\ha-maxcube.md:55`).

**P2 – Pairing/`n:`/`N:`/`x:`/`m:` ist technisch belegt, aber bewusst nicht in der Integration.**
- README nennt Pairing „nicht unterstützt"; Umsetzung wäre v1.9.0 mit Admin-Guard, Bestätigung, Polling-Pause und `A:`-Zwang (`[workspace]\SecondBrain\wiki\projekte\ha-maxcube.md:20`; [[konzepte/offene-fragen]] `:114`). `n:`/`N:` funktionieren am Cube (zweimal beobachtet: Schlafzimmer 18:15, Büro 19:51; Zufall/HA-Neuladen nicht vollständig ausgeschlossen); `m:` schreibt Metadaten in 1900-Byte-Blöcken und wurde live mit `A:` quittiert und gegenlesen (`...\wiki\konzepte\max-cube-protokoll.md:17-18,22`; [[fragen/2026-11-22-maxcube-pairing-in-integration]]). `a:` bleibt tabu (Werksreset), `q:` beendet nur die Verbindung, Reboot läuft über UDP `R` (port 23272) (dieselbe Seite `:16,31`). **Für ha-maxcube:** Produktentscheidung, kein Code-Defizit; die ADR 0018 hält den Cube als Bestandsausnahme mit Tado-Wärmeanforderung (`[workspace]\SecondBrain\wiki\entscheidungen\heizung-und-funk.md:25-27`).

**P3 – Quality-Scale-Platinum ist der nächste erreichbare Qualitätsschritt.**
- Gold erreicht; `async-dependency` und `strict-typing` offen (`[workspace]\SecondBrain\wiki\projekte\ha-maxcube.md:19,118`). Prüflage: Ruff, MyPy (20 Dateien), xenon, 147 HA-/175 Unit-Tests, Coverage 96,43 % (letzte Messung v1.8.2), hassfest/HACS/CodeQL; `ha-tests-min` gegen HA 2025.3.0 ist **blockend** (dieselbe Datei `:114,117-120`). Platinum ist der einzige noch namhaft offene Qualitäts-Schritt; Pairing ist Produktentscheidung (P2).

---

## 2. (a) Bereits in `ha-maxcube` umgesetzt — mit Belegen

| Umsetzung | Beleg |
|---|---|
| Modus+Temperatur zusammen (`set_temperature_mode`, `MANUAL`), `off` = MANUAL + 4,5 °C, `HEAT` = letzter echter Sollwert; 4,5/30,5 °C nicht gemerkt | `...\wiki\projekte\ha-maxcube.md:36-40`; `...\climate.py:440-472`; `...\climate.py:186-196` |
| `hvac_action` ohne erfundenes `IDLE`; expliziter Sollwert bei `auto` bleibt stehen | `...\wiki\projekte\ha-maxcube.md:55-56`; [[fragen/2026-11-25-ha-maxcube-sollwerte-hvac-action-gruppenadressen]] `:16-17` |
| v1.8.6 Sollwert-/Modus-Guard gegen Poll-Cache | `...\wiki\projekte\ha-maxcube.md:15,34`; `...\climate.py:170-175,448-457` |
| 90-%-Funkgrenze, No-Change-Guard, 300-s-Verifikation, **ein** automatischer Retry | `...\const.py:21,24`; `...\schedule.py:232-249`; `...\coordinator.py:647-679`; `...\wiki\projekte\ha-maxcube.md:47,96`; [[konzepte/offene-fragen]] `:98` |
| Discovery nur Port 23272, bei Belegung `[]` statt ephemeralem Port | `...\wiki\projekte\ha-maxcube.md:50`; `...\discovery.py:75` |
| Serial als `unique_id`, Host nur `data["host"]`, Seriennummer aus Logs/Fehlern entfernt | `...\wiki\projekte\ha-maxcube.md:85,107`; [[projekte/zte-h186]] `:21` (gleiche Regel) |
| Unveränderlicher Snapshot pro Poll, serialisiert im Worker; L-Nachricht eintragsweise geparst | `...\snapshot.py:1-4,79-124`; `...\coordinator.py:715-723`; `...\wiki\projekte\ha-maxcube.md:64,85,110` |
| `q:`-Teardown, sauberes Shutdown, Cancel-Schutz; Patch 1.8.1/1.8.2 | `...\wiki\projekte\ha-maxcube.md:97,108`; `...\coordinator.py:615-645`; [[konzepte/offene-fragen]] `:113` |
| Diagnostics redaktieren (Serie/Host/Name) | `...\diagnostics.py:1,7,42-50`; Regel 15 in `...\app-maxcube\docs\ha-maxcube-erkenntnisse.md:478` |
| H-/S-Status parsen (Duty Cycle, freie Slots, H-Fehler Bits) | `...\cube.py:73-76,97-104,255`; `...\wiki\konzepte\max-cube-protokoll.md:15` |
| `0x82`-Anzeigeknöpfe am Wandthermostat, live bestätigt (Zustand nicht rücklesbar) | `...\wiki\projekte\ha-maxcube.md:54` (Q54 in [[konzepte/offene-fragen]] `:97`); `...\wiki\konzepte\max-cube-protokoll.md:27`; Regel 13 in `...\app-maxcube\docs\ha-maxcube-erkenntnisse.md:474-475` |
| Wochenprogramm: 13 Slots/Tag, Samstag = 0, 5-min-Raster, 24:00, eigene Kodierung gegen halbe Grade der Bibliothek | `...\wiki\projekte\ha-maxcube.md:85`; `...\wiki\konzepte\max-cube-protokoll.md:28-29`; [[fragen/2026-11-24-app-maxcube-byte-abgleich-python-java]] `:12-15` |
| Injizierte Uhr, defensives Parsing, ungültiges Längenbyte verworfen, Reconfigure-Fehler `unknown` | `...\wiki\projekte\ha-maxcube.md:64-67,110` |

**Kurzfassung (Ableitung aus der Tabelle):** Regeln 1–15 der 26 Übernahmeregeln sind, soweit sie HA-Semantik betreffen, in `ha-maxcube` erfüllt; die Abweichungen liegen nicht im Code, sondern in Hardware-/Produktfragen (siehe §3 und §4). Für Regel 9 (Schreibverifikation nach 300 s) ist nur die Umsetzung, nicht die genaue Kostenkonstante pro Telegramm belegt (siehe Q58 in §3).

---

## 3. (b) Noch offen / direkt auf `ha-maxcube` anwendbar (priorisiert)

1. **Cube-Warteschlange beobachten statt raten:** Bei erneutem Sollwert-Übersprechen DEBUG-Log mitlaufen lassen und `s:`-Telegramme gegen `L:`-Antworten abgleichen; bis dahin 60 s Abstand zwischen Mehrraum-Befehlen. `(unbelegt im Wiki)` — `...\wiki\fragen\2026-11-25-ha-maxcube-sollwerte-hvac-action-gruppenadressen.md:33,47`.
2. **Port-Blockade 62910:** Zeitweise Unerreichbarkeit nach Inclusion/Metadaten-Sitzungen mit Timeout/Reconnect-Beobachtung versehen; Ursache weiter `(unbelegt)`. `...\wiki\konzepte\max-cube-protokoll.md:68`; `...\wiki\projekte\ha-maxcube.md:112`; Regel 24 in `...\app-maxcube\docs\ha-maxcube-erkenntnisse.md:502-503`.
3. **`0x22`-Stabilität prüfen:** Bleibt die korrigierte C-Raumadresse nach Cube-Neustart und Wochenprogrammwechsel erhalten? `(unbelegt)`. `...\wiki\projekte\ha-maxcube.md:135`.
4. **Ursache des Speicherschadens 22.11. (leere M-/L-Zeilen):** weiter unbekannt; sieben von neun Thermostaten neu angelernt, Datenrückkehr nach Pairing beobachtet, Zufall nicht ausgeschlossen. `...\wiki\konzepte\offene-fragen.md:46,96`; `...\wiki\projekte\ha-maxcube.md:95,133-134`.
5. **Boost-Ist-Temperatur:**]`parse_l_message` der Bibliothek verwirft sie; ob der Frame sie wirklich trägt, ist `(unbelegt)`. Nicht ungeprüft übernehmen. `...\wiki\quellen\gedaechtnis-ha-maxcube-technik.md:25,34`; `...\wiki\quellen\app-maxcube-protokoll-referenzen.md:25,37`; Regel 23 in `...\app-maxcube\docs\ha-maxcube-erkenntnisse.md:500-501`.
6. **Q58 klären:** 2,1–2,5 % vs. 2,8 % je Telegramm; die 90-%-Grenze ist ein Puffer, kein exakter Kostenwert. `...\wiki\konzepte\offene-fragen.md:101`; `...\wiki\konzepte\max-cube-protokoll.md:25`.
7. **Platinum-Regeln `async-dependency`, `strict-typing`:** einzige noch offene Quality-Scale-Schulden; Gold steht. `...\wiki\projekte\ha-maxcube.md:19,118`.
8. **Pairing v1.9.0 (Produktentscheidung):** nur mit Freigabe, Admin-Service, Bestätigungsdialog, Polling-Pause und `A:`-Zwang. `...\wiki\projekte\ha-maxcube.md:20,111`; `...\wiki\konzepte\offene-fragen.md:114`.
9. **Herkunft der GPL-Docstrings aus PR #3:** PR geschlossen/nicht gemergt, Funktion kam über PR #17; Herkunft `(unbelegt)`. `...\wiki\projekte\ha-maxcube.md:118,136`; `...\wiki\konzepte\offene-fragen.md:45`.
10. **Doku-Abgleich:** `docs/ENGINEERING.md` wurde im Working Tree nachgezogen, aber nicht committet; `README.de.md` bleibt Übersetzungsduplikat. `...\wiki\projekte\ha-maxcube.md:79,118`; [[konzepte/offene-fragen]] `:67`.

---

## 4. (c) Nur für die C#-App `xplat-maxcube` relevant / nicht direkt auf `ha-maxcube` übertragbar

Diese Regeln sind aus Java-REA und C#-Zielarchitektur abgeleitet und betreffen den **eigenen Protokollstack**, nicht die HA-Integration mit `maxcube-api`:

- Eigene C#-Protokollschicht, Bouni als Spec (MIT), Python-Logik als Verhaltensoracle, Java-REA nur als Quervergleich; keine Fremdbibliothek als Fundament, kein Cloud-/Krypto-/Firmware-Pfad. `[workspace]\SecondBrain\wiki\fragen\2026-11-24-app-maxcube-bester-weg.md:12-15`; [[quellen/app-maxcube-protokoll-referenzen]] `:18-20`.
- FrameType-Codes/Kategorien aus `FrameType.java:9-34`; LSB-first im Byte, Big-Endian zwischen Bytes; Wochenprofil `0x10`, Byte 10 Bit 0–2 Wochentag, Bit 4 Telegramm-1-Flag; `7 + 6` Telegramme für 13 Punkte. `...\app-maxcube\docs\ha-maxcube-erkenntnisse.md:482-492`; [[fragen/2026-11-24-app-maxcube-byte-abgleich-python-java]] `:12,15`; [[anleitungen/maxcube-0x10-mitschnitt]] `:12,26`.
- Port-Trennung: 62910 Cube-TCP, 23272 UDP Discovery/Reboot, 54321 virtueller Cube, 63121 dynamischer Web-UI-Port der Hersteller-Software; die `B:/G:/J:/P:/O:/V:/W:`-Familie gehört zum HTTP-Remote-Proxy der seit 01.07.2023 abgeschalteten Cloud und bleibt ausgeschlossen. `...\app-maxcube\docs\ha-maxcube-erkenntnisse.md:451-452,493-494`; [[fragen/2026-11-24-maxcube-remote-proxy-opcodes]] `:12-16`; `...\wiki\konzepte\max-cube-protokoll.md:23,72`.
- Kein Jetty/HTTP nachbauen, native UI; keine Werte aus `fake_cube.py` als Hardwarefakt. `...\app-maxcube\docs\ha-maxcube-erkenntnisse.md:493-494,504`.
- Byte-Abgleich Python↔Java ist erledigt (Regel 22 durchgestrichen); neue Evidenz darf `UNBEKANNT` erst nach Beleg in Fakt umwandeln (Regel 26). `...\app-maxcube\docs\ha-maxcube-erkenntnisse.md:498-506`; [[fragen/2026-11-24-app-maxcube-byte-abgleich-python-java]].

---

## 5. Qualitätsmuster aus `welock-bluetooth`, `zte-h186`, `tsun` — auf `ha-maxcube` übertragbar

| Muster | Beleg | Anwendung auf `ha-maxcube` |
|---|---|---|
| **Build → Test → Verify → Compare → Decide → Deploy**, roter Regressionstest zuerst, vollständige Gates vor jeder Version | [[projekte/zte-h186]] `:27-39` (9 Iterationen, 213→232 Tests, 95,00→95,14 %) | Genau das wurde bei v1.8.6 gemacht (zwei rote Tests vor dem Guard-Fix, §1). Für P1-Themen (Warteschlange, Port) künftig genauso: zuerst Test, dann Fix. |
| **Pflicht-Snapshot vor Live-Update, danach Read-back gegen Entitäten/Logs** | [[projekte/zte-h186]] `:39`; `...\wiki\projekte\ha-maxcube.md:42,100-101` | Schon etabliert (Snapshots `563d09ff`/`dbd255eb`, HACS-Installation mit 0 Repairs); weiterhin bei jedem HACS-Update Pflicht. |
| **Release-Konsistenzchecks** (Manifest/Pyproject/CHANGELOG/EXPECTED_VERSION) + Regressionstests für jeden der fünf Teardown-/Storage-/Repairs-/Log-Funde | [[projekte/welock-bluetooth]] `:31-33` | Bei `ha-maxcube` existiert ein Release-Workflow mit Tag/Manifest-Prüfung (fehlgeschlagener Tag v1.8.4 auf `fd8f216` wurde korrekt abgebrochen; `...\wiki\projekte\ha-maxcube.md:52`), aber kein expliziter Konsistenzcheck-Bericht im Wiki → sinnvolle Ergänzung `(unbelegt)`. |
| **Coverage-Floor in CI** (WeLock 98,46 % bei Floor 95 %) und echte HA-Testklassen statt Stubs (TSUN `pytest-homeassistant==2026.11.2`, 61 Tests, 76 %) | [[projekte/welock-bluetooth]] `:25`; [[projekte/tsun]] `:52,68` | `ha-maxcube` hat 96,43 % letzte Messung v1.8.2 und echte HA-Suite inkl. blockendem `ha-tests-min` (`...\wiki\projekte\ha-maxcube.md:114,119-120`) — kein Floor im Wiki belegt `(unbelegt)`. |
| **Review-Punkte einzeln umsetzen, Admin-Services für destruktive Aktionen** | [[projekte/welock-bluetooth]] `:27-29,48` (Frenck-PR #14219 gemergt) | Direktes Vorbild für die v1.9.0-Pairing-Entscheidung: Admin-Guard + Bestätigung + Polling-Pause + `A:`-Zwang (`...\wiki\projekte\ha-maxcube.md:20`). |
| **Diagnostics-Redaktion und stabile Identität** (Serie statt Adresse/Entry-ID, Host nur `data["host"]`) | [[projekte/zte-h186]] `:21,51`; [[projekte/tsun]] `:46,52` | In `ha-maxcube` bereits umgesetzt (`...\wiki\projekte\ha-maxcube.md:85,107`; `...\diagnostics.py:1,42-50`). |
| **Wirkungslose Kommandos nicht als Entität anbieten; `retain=False`; `RestoreEntity`; verwaiste Registry-Einträge dokumentieren** | [[projekte/tsun]] `:69-70,80,86` | Für `ha-maxcube`: Pairing-Knopf erst mit echtem Protokollweg anbieten (P2); `0x82` bewusst als **Knopf** statt Schalter, weil Zustand nicht rücklesbar (`...\wiki\konzepte\max-cube-protokoll.md:27`). |
| **Bewusst verworfene Maßnahmen begründen** (TSUN: A-25, A-29, A-19-Teil, A-13, QoS, `quality_scale`-Deklaration) | [[projekte/tsun]] `:52` | `ha-maxcube` dokumentiert verworfene stehende Verbindung und MAC als Registry-Connection bereits (`...\wiki\projekte\ha-maxcube.md:82`); gleiche Praxis für Pairing/Port-Themen fortführen. |
| **Unabhängige Gegenprüfung** (Sonnet PASS inkl. Mutationstest; mehrfache Claude-Durchläufe bei TSUN) | [[projekte/welock-bluetooth]] `:33,61`; [[projekte/tsun]] `:42,46,50` | Bei `ha-maxcube` 22.11. Sonnet-Gegenprüfung (kein kritischer Fund), 24.11. erneut Sonnet bei Quickwins (`...\wiki\projekte\ha-maxcube.md:68,107`) — bewährt, weiterhin vor Releases nutzen. |

**Gemeinsamer Nenner:** Alle drei Vergleichsprojekte sind Quality Scale Gold, haben CI-Gates grün, Redaktionsregeln und einen dokumentierten Upgrade-Pfad mit Snapshot; TSUN und WeLock zeigen, dass HACS-Aufnahme und Platinum-Schulden getrennt zu behandeln sind ([[projekte/welock-bluetooth]] `:25-29,52`; [[projekte/tsun]] `:52`; `...\wiki\projekte\ha-maxcube.md:19`).

---

## 6. Antworten auf die einzelnen Recherchefragen (kompakt)

**Was sagen die zentralen Wiki-Seiten?**
- [[projekte/uebersicht]] verortet `ha-maxcube` als HACS-Integration mit Reifegrad und Versionsstand; die Einzelpage `[workspace]\SecondBrain\wiki\projekte\ha-maxcube.md:14-20` ist maßgeblich für Stand, Gold-Status und Pairing-Offenheit.
- [[quellen/app-maxcube-ha-maxcube-erkenntnisse]] liefert die 26 Regeln, die FrameType-Tabelle und das Funkbudget; [[quellen/gedaechtnis-ha-maxcube-technik]] `:15-27` die dauerhaften Bibliotheksfallstricke; [[quellen/app-maxcube-protokoll-referenzen]] `:23-26` die Bitkodierung, L-Parser-Regel und Duty-Cycle-Wartezeiten.
- [[konzepte/max-cube-protokoll]] `:15-32` ist die Hardware-/Protokoll-Zentralstelle; [[fragen/2026-11-25-ha-maxcube-sollwerte-hvac-action-gruppenadressen]] `:14-34` und [[fragen/2026-11-25-maxcube-readback-und-setup-read]] `:12-16` die aktuellsten Qualitätsfunde.
- [[anleitungen/maxcube-0x10-mitschnitt]] `:12` stellt klar: „Mitschnitt" ist ein **Sendeprotokoll**, kein Paket-Capture; `A:`-Quittung `UNBEKANNT`.
- [[entscheidungen/heizung-und-funk]] `:25-27` (ADR 0018) begründet den Cube als Bestandsausnahme; ADR 0026 (`:37-39`) betrifft WeLock, nicht MAX!.

**Was besagen die 26 Übernahmeregeln zusammengefasst?**
- 1–15 (Python-Logik): Verbindung pro Poll neu, Port 62910, Modus+Temperatur zusammen, Halbgrade, Grenzwerte, 13 Slots/7 pro Telegramm, 90-%-Grenze, 300-s-Verifikation, `Error` statt `Link_Error`, Batterie-Hold, UDP 23272, `0x82`, Snapshot, Redaktion — `...\app-maxcube\docs\ha-maxcube-erkenntnisse.md:449-478`.
- 16–21 (Java-REA): FrameTypes, Bitreihenfolge, `0x10`-Felder, nur geänderte Tage, Samstag = 0, Web-UI nicht nachbauen — dieselbe Datei `:482-494`.
- 22–26 (offen/erledigt): Byte-Abgleich erledigt, Boost-Ist-Temperatur offen, Port-Blockade beobachten, `fake_cube.py` kein Hardwarefakt, `UNBEKANNT` nur mit neuer Evidenz umwandeln — dieselbe Datei `:498-506`.

**Welche Hardware-Erkenntnisse sind qualitätsrelevant?**
- Nur eine TCP-Verbindung; `a:` Werksreset, `q:` nur Verbindungsende, UDP `R` Reboot; 1900-Byte-`m:`-Blöcke mit `A:`; M-/L-Inversion; 13 Slots/Tag, `7 + 6` Telegramme; `0x82` am Gerät verifiziert; 90-%-Schreibgrenze; `Error` brauchbar, Batterie flackert — `...\wiki\konzepte\max-cube-protokoll.md:16-31,44-46` und [[anleitungen/maxcube-0x10-mitschnitt]] `:12-16`. Pairing-Erfolge (18:15, 19:51) sind zweimal beobachtet, aber Zufall/HA-Neuladen nicht ausgeschlossen (diese Seite `:20-22`).

**Welche Qualitätsmuster aus den Vergleichsprojekten passen?** → §5 (neun Muster mit Belegen).

**Welche offenen Widersprüche bestehen?**
- **Offen:** Q58 Funkkosten 2,1–2,5 % vs. 2,8 % (`...\wiki\konzepte\offene-fragen.md:101`); Port-Blockade-Ursache (`...\wiki\konzepte\max-cube-protokoll.md:68`); Datenverlust-Ursache 22.11. (`...\wiki\konzepte\offene-fragen.md:96`); Boost-Ist-Temperatur ([[quellen/gedaechtnis-ha-maxcube-technik]] `:34`); `0x22`-Stabilität (`...\wiki\projekte\ha-maxcube.md:135`); GPL-Docstring-Herkunft (`...\wiki\konzepte\offene-fragen.md:45`).
- **Aufgelöst:** „maximal 7 Schaltpunkte je Tag" → 13 je Tag, 7 je Telegramm (`...\wiki\konzepte\max-cube-protokoll.md:28,71`); „`m:` nicht belegt" → im Bytecode belegt, live quittiert (diese Seite `:18,67`); „`a:` Geräte-Reset" → Java-seits unbelegt, Werksreset; `q:` nur Verbindung (`:16`); „Read-back = Hardwarebestätigung" → widerlegt ([[fragen/2026-11-25-maxcube-readback-und-setup-read]] `:12,15-16`); v1.8.3-Regel „alle Sollwert-Wege → MANUAL" → durch 1.8.4/1.8.5-Semantik präzisiert (`...\wiki\projekte\ha-maxcube.md:48`); „IDLE bei fehlendem Ventil" → behoben (`:55`); CHANGELOG 1.6.0 vs. 1.6.1 → durch 1.8.x überholt (`:76-78`); Remote-Proxy-Opcodes → eigenes HTTP-Protokoll, ausgeschlossen ([[fragen/2026-11-24-maxcube-remote-proxy-opcodes]] `:12`).

---

## 7. Belegindex (absolute Pfade, für die Zeilenangaben in dieser Notiz)

- `[workspace]\SecondBrain\wiki\projekte\ha-maxcube.md`
- `[workspace]\SecondBrain\wiki\konzepte\max-cube-protokoll.md`
- `[workspace]\SecondBrain\wiki\konzepte\offene-fragen.md`
- `[workspace]\SecondBrain\wiki\quellen\gedaechtnis-ha-maxcube-technik.md`
- `[workspace]\SecondBrain\wiki\quellen\app-maxcube-protokoll-referenzen.md`
- `[workspace]\SecondBrain\wiki\fragen\2026-11-25-ha-maxcube-sollwerte-hvac-action-gruppenadressen.md`
- `[workspace]\SecondBrain\wiki\fragen\2026-11-25-maxcube-readback-und-setup-read.md`
- `[workspace]\SecondBrain\wiki\fragen\2026-11-24-app-maxcube-byte-abgleich-python-java.md`
- `[workspace]\SecondBrain\wiki\fragen\2026-11-24-maxcube-remote-proxy-opcodes.md`
- `[workspace]\SecondBrain\wiki\fragen\2026-11-24-app-maxcube-bester-weg.md`
- `[workspace]\SecondBrain\wiki\anleitungen\maxcube-0x10-mitschnitt.md`
- `[workspace]\SecondBrain\wiki\entscheidungen\heizung-und-funk.md`
- `[workspace]\SecondBrain\wiki\projekte\welock-bluetooth.md`
- `[workspace]\SecondBrain\wiki\projekte\zte-h186.md`
- `[workspace]\SecondBrain\wiki\projekte\tsun.md`
- `[workspace]\app-maxcube\docs\ha-maxcube-erkenntnisse.md` (Vorlage der 26 Regeln mit Zeilennummern)
- `[workspace]\ha-maxcube\custom_components\maxcube_local\` (const.py, climate.py, coordinator.py, schedule.py, health.py, snapshot.py, diagnostics.py, discovery.py, cube.py)

**Hinweis zur Zitierweise:** `...\wiki\…` in dieser Datei ist eine Abkürzung für `[workspace]\SecondBrain\wiki\…`; `...\app-maxcube\…` bzw. `...\ha-maxcube\…` für den jeweiligen Ordner unter `[workspace]\`. Die Abkürzungen sind nur in dieser Notiz verwendet, nicht in den Belegen selbst.

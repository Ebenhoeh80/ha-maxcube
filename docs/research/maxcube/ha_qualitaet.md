# Home-Assistant- und HACS-Qualitätsmuster, die auf ha-maxcube anwendbar sind

Stand: 2026-11-27. Webquellen sind mit URL und Abrufdatum zitiert; lokale Projekt- und Wiki-Dateien mit Dateipfad und Stand. Nicht belegbare Aussagen sind ausdrücklich `(unbelegt)` markiert. Es wurden keine Dateien geändert und keine Live-Systeme berührt.

## KQ1: Wo steht ha-maxcube gemessen an den offiziellen HA-/HACS-Regeln?

### Takeaway

- ha-maxcube deklariert `quality_scale: "gold"`; die zugehörige `quality_scale.yaml` ist ehrlich gepflegt und lässt genau zwei Platinum-Regeln offen (`async-dependency`, `strict-typing`), während `inject-websession` mit Grund exempt ist (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\custom_components\maxcube_local\manifest.json`; `...\quality_scale.yaml`).
- Das offizielle Stufenmodell verlangt für eine Stufe jeweils alle Regeln darunter; Platinum umfasst genau `async-dependency`, `inject-websession` und `strict-typing` (Abruf 2026-11-27: https://developers.home-assistant.io/docs/core/integration-quality-scale/; Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/rules/).
- Der lokale Stand ist HACS-konform aufgebaut: ein Integrationsordner, `manifest.json` mit `domain`, `documentation`, `issue_tracker`, `codeowners`, `name`, `version`, sowie `hacs.json` mit `name` (Abruf 2026-11-27: https://hacs.xyz/docs/publish/integration/; lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\hacs.json`).

### Cited Findings

- Die Quality Scale hat laut offizieller Sammelseite 54 Regeln: 20 Bronze, 10 Silber, 21 Gold, 3 Platinum; die Liste folgt hassfest (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/rules/).
- Die Stufe steht im `manifest.json`; `quality_scale.yaml` listet `done`/`todo`/`exempt` mit Begründung, und hassfest prüft die Datei auf `done` oder begründetes `exempt`; neue Stufen werden von Reviewern und Core-Team bestätigt (Abruf 2026-11-27: https://developers.home-assistant.io/docs/core/integration-quality-scale/).
- Bronze = UI-Setup, getesteter Config Flow, Unique IDs, Doku; Silber = Fehler/Offline, Reauth, Owner, >95 % Coverage; Gold = Discovery, Devices, Translations, Diagnostics, Repairs, vollständige Doku; Platinum = async dependencies, geteilte Web-Session, strict typing (Abruf 2026-11-27: https://developers.home-assistant.io/docs/core/integration-quality-scale/).
- Das lokale Manifest meldet `domain: maxcube_local`, `iot_class: local_polling`, `requirements: ["maxcube-api>=0.4.3"]`, `dependencies: ["frontend", "http"]`, `quality_scale: "gold"`, `version: "1.8.6"`; `hacs.json` nennt HA-Minimum `2025.3.0`, `zip_release: true`, `filename: maxcube_local.zip` (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\custom_components\maxcube_local\manifest.json`; `[workspace]\ha-maxcube\hacs.json`).
- Bronze/Silber/Gold sind in der lokalen Datei bis auf drei begründete `exempt`-Fälle (`brands`, `docs-conditions`, `docs-triggers`, `reauthentication-flow`) als `done` markiert; `test-coverage: done` behauptet 96,4 % und einen CI-Floor von 95 % (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\custom_components\maxcube_local\quality_scale.yaml`).
- HACS verlangt genau eine Integration pro Repo unter `custom_components/`, alle Laufzeitdateien im Integrationsordner und mindestens Brand-Asset `icon.png`; GitHub Releases sind optional, aber bevorzugt (Abruf 2026-11-27: https://hacs.xyz/docs/publish/integration/).
- Für die Default-Liste prüft HACS unter anderem öffentliches Repo, Topics, HACS Action ohne Errors/Ignores, Hassfest, vollständiges Release, Owner, OSI-Lizenz, Repo-Beschreibung und JSON-/Sortier-Lint (Abruf 2026-11-27: https://hacs.xyz/docs/publish/include/).
- HACS ist seit 2026.11 als Marketplace in Home Assistant integriert (Abruf 2026-11-27: https://hacs.xyz/docs/publish/start).

### Inferences

- Konkrete Verbesserung 1: Die Deklaration `gold` ist konsistent; Platinum sollte erst nach Erfüllung von `async-dependency` und `strict-typing` gesetzt werden, nicht durch Ändern der YAML allein (Begründung: https://developers.home-assistant.io/docs/core/integration-quality-scale/, Abruf 2026-11-27).
- Konkrete Verbesserung 2: Die vier `exempt`-Begründungen sind plausibel, weil das Repo HACS-verteilt wird, keine Conditions/Trigger und keine Authentifizierung existiert (lokal, Stand 2026-11-27: `...\quality_scale.yaml`; Quellenwertung: lokale Erklärung, nicht offiziell bestätigt).
- Konkrete Verbesserung 3: `inject-websession: exempt` ist offiziell gedeckt: die Regel gilt nicht bei Modbus, Bluetooth oder rohem TCP-Socket; ha-maxcube spricht TCP (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/inject-websession/).

### Gaps

- Es ist nicht belegt, ob ha-maxcube bereits in der HACS-Default-Liste geführt wird; die Wiki-Notiz zu PR #14219 betrifft welock, nicht ha-maxcube `(unbelegt)` (lokal, Stand 2026-11-27: `[workspace]\SecondBrain\wiki\projekte\welock-bluetooth.md`).
- Es ist nicht belegt, ob alle Default-Checks (Topics, Beschreibung, Lizenz, Release-Vollständigkeit) aktuell grün sind `(unbelegt)` (Abruf 2026-11-27: https://hacs.xyz/docs/publish/include/).

## KQ2: Wie lässt sich die offene Platinum-Regel async-dependency erfüllen?

### Takeaway

- Die Regel verlangt, dass die Bibliothek selbst für asyncio geschrieben ist; `async_add_executor_job` für Bibliotheksaufrufe gilt im Review gerade als Hinweis auf einen Verstoß (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/async-dependency/).
- ha-maxcube erfüllt das nicht: Der gesamte `maxcube-api`-Verkehr läuft über einen eigenen Single-Thread-Executor; die Bibliothek nutzt blockierende `socket`-Calls (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\custom_components\maxcube_local\coordinator.py`; Abruf 2026-11-27: https://raw.githubusercontent.com/uebelack/python-maxcube-api/master/maxcube/connection.py).

### Cited Findings

- Positivbeispiel der Regel ist `await client.get_data()`, Negativbeispiel `await hass.async_add_executor_job(client.get_data)`; bei rohen Sockets empfiehlt die Regel asyncio-Streams, bei HTTP aiohttp/httpx (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/async-dependency/).
- Allgemein blockieren Netzwerk-I/O und `sleep` den Event Loop; HA empfiehlt Executor oder Async-Alternative (Abruf 2026-11-27: https://developers.home-assistant.io/docs/asyncio_blocking_operations/).
- Der Coordinator begründet seinen `ThreadPoolExecutor(max_workers=1, thread_name_prefix="maxcube_io")` damit, dass ein `asyncio.Lock` bei Task-Cancel freigegeben würde, während der Executor-Thread noch spricht;alle Poll-, Command- und Snapshot-Calls werden darüber serialisiert (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\custom_components\maxcube_local\coordinator.py`).
- Pro Poll wird bewusst eine neue Verbindung geöffnet und geschlossen, damit die `H:`-Zeile mit Duty Cycle und freien Slots frisch ist und andere Clients dazwischenkommen; der Config Flow prüft die Verbindung ebenfalls im Executor, der Reboot-Button nutzt `async_add_executor_job` (lokal, Stand 2026-11-27: `...\coordinator.py`; `...\config_flow.py`; `...\button.py`).
- `maxcube/connection.py` erzeugt `socket.socket(socket.AF_INET, socket.SOCK_STREAM)`, setzt `settimeout(2.0)` und nutzt `recv`/`send`; die Datei ist nur teilweise annotiert, `pyproject.toml` der Bibliothek enthält nur Black-/isort-Konfiguration (Abruf 2026-11-27: https://raw.githubusercontent.com/uebelack/python-maxcube-api/master/maxcube/connection.py; https://raw.githubusercontent.com/uebelack/python-maxcube-api/master/pyproject.toml).
- Der Repo-Tree von `uebelack/python-maxcube-api` (Commit `0d9351ae…`) enthält keine `py.typed`-Datei (Abruf 2026-11-27: https://api.github.com/repos/hackercowboy/python-maxcube-api/git/trees/master?recursive=1).
- Der Core-Legacy-`maxcube` nutzt dieselbe Bibliothek in Version 0.4.3 und ist mit `quality_scale: legacy` markiert; er hat keinen `config_flow` (Abruf 2026-11-27: https://raw.githubusercontent.com/home-assistant/core/dev/homeassistant/components/maxcube/manifest.json).

### Inferences

- Konkrete Verbesserung 4: Eigenen typisierten Async-Client auf `asyncio.open_connection` aufbauen (`StreamReader`/`StreamWriter`, zeilenbasiertes `H:`/`M:`/`C:`-Protokoll, Timeouts via `asyncio.wait_for`), die bestehende Snapshot-Trennung in `coordinator.py` beibehalten und die Sync-Bibliothek nur als Parser-Referenz nutzen (Begründung: https://contributors.home-assistant.io/core/quality-scale/async-dependency/, Abruf 2026-11-27).
- Konkrete Verbesserung 5: Die lokale Serialisierung nicht einfach durch ein `asyncio.Lock` ersetzen; die dokumentierte Cancel-Lücke und der als Deadlock-Falle beschriebene Write-Readback-Pfad müssen im Async-Design explizit gelöst werden (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\custom_components\maxcube_local\coordinator.py`).
- Konkrete Verbesserung 6: `quality_scale.yaml` kann `async-dependency` erst auf `done` setzen, wenn keine Executor-Aufrufe für Bibliotheks-I/O mehr existieren; `inject-websession` bleibt wegen rohem TCP exempt (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/async-dependency/; https://contributors.home-assistant.io/core/quality-scale/inject-websession/).

### Gaps

- Es gibt keinen Beleg für eine bereits existierende async-Variante von `maxcube-api` `(unbelegt)` (Abruf 2026-11-27: https://api.github.com/repos/hackercowboy/python-maxcube-api/git/trees/master?recursive=1).
- Es gibt keine Messwerte zum Executor-Overhead oder zur Zahl blockierender Aufrufe pro Poll `(unbelegt)`; die Regel nennt Kosten, aber keine Schwelle (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/async-dependency/).

## KQ3: Wie lässt sich die offene Platinum-Regel strict-typing erreichen?

### Takeaway

- Die Regel verlangt vollständige Typisierung, einen Eintrag in `.strict-typing` in Core und eine typisierte Bibliothek mit `py.typed` nach PEP 561; ohne `py.typed` sind alle Library-Typen `Any` (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/strict-typing/).
- ha-maxcube hat die strukturellen Vorarbeit bereits: ein typisierter Config Entry `type MaxCubeConfigEntry = ConfigEntry[MaxCubeCoordinator]`, der in Setup, Plattformen, Diagnostics, Issues und Config Flow durchgehend verwendet wird; die mypy-Konfiguration ist aber nicht strict und die Bibliothek liefert kein `py.typed` (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\custom_components\maxcube_local\coordinator.py`; `...\pyproject.toml`; Abruf 2026-11-27: https://api.github.com/repos/hackercowboy/python-maxcube-api/git/trees/master?recursive=1).

### Cited Findings

- Hassfest prüft bei `done`: Eintrag in `.strict-typing` und `py.typed` bzw. `types-`-Stubs jeder Manifest-Requirement; bei `done` zusammen mit `runtime-data` müssen `async_setup_entry`, `async_unload_entry`, Plattformen, `diagnostics.py` und Options Flow den typisierten Config Entry nutzen; Ausnahmen gibt es keine (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/strict-typing/).
- Die lokale `pyproject.toml` setzt `ignore_missing_imports = true`, `check_untyped_defs = true`, `python_version = "3.13"` und deaktiviert `arg-type` für `maxcube_local`, `maxcube_local.config_flow` und `maxcube_local.climate` (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\pyproject.toml`).
- `MaxCubeConfigEntry` ist in `coordinator.py` definiert und wird nachweislich in `__init__.py`, `config_flow.py`, `diagnostics.py`, `issues.py`, `entity.py`, `button.py`, `climate.py`, `binary_sensor.py` und `sensor.py` verwendet (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\custom_components\maxcube_local\`).
- Der CI-Job `ha-tests` installiert mypy separat und ruft `mypy custom_components/maxcube_local` auf; es gibt keinen `--strict`-Schalter (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\.github\workflows\tests.yml`).
- Der Bibliotheks-Tree enthält `maxcube/__init__.py` als leere Datei und kein `py.typed`; `Connection.__read_buffered_msg` gibt implizit `None` zurück, obwohl `-> Message` annotiert ist — ein konkretes Beispiel dafür, dass die Bibliothek nicht strict typisiert ist (Abruf 2026-11-27: https://api.github.com/repos/hackercowboy/python-maxcube-api/git/trees/master?recursive=1; https://raw.githubusercontent.com/uebelack/python-maxcube-api/master/maxcube/connection.py).

### Inferences

- Konkrete Verbesserung 7: `[tool.mypy]` auf `strict = true` (oder die entsprechenden Einzelflags) umstellen, `ignore_missing_imports` und den `arg-type`-Override entfernen und den CI-Aufruf auf `mypy --strict custom_components/maxcube_local` festlegen (Begründung: https://contributors.home-assistant.io/core/quality-scale/strict-typing/, Abruf 2026-11-27).
- Konkrete Verbesserung 8: Der Async-Client aus Verbesserung 4 sollte von Anfang an `py.typed` enthalten und `MaxCubeConfigEntry` über alle Entry-Points tragen; das erledigt `async-dependency` und `strict-typing` in einem Schritt (Begründung: https://contributors.home-assistant.io/core/quality-scale/async-dependency/; https://contributors.home-assistant.io/core/quality-scale/strict-typing/, Abruf 2026-11-27).
- Konkrete Verbesserung 9: Als Zwischenschritt eigene `types-maxcube`-Stubs ablegen, falls die Bibliothek nicht geforkt wird; offiziell sind `types-`-Stubs als Alternative zu `py.typed` zugelassen (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/strict-typing/).
- Der typisierte Config Entry ist bereits vorbildhaft umgesetzt und entspricht der offiziellen `runtime-data`-Erwartung; hier besteht kein Handlungsbedarf (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/strict-typing/; lokal, Stand 2026-11-27: `...\coordinator.py`).

### Gaps

- Die Regel nennt ausdrücklich `.strict-typing` im Core-Repository; wie hassfest das für eine HACS-Custom-Integration ersetzt, ist in den gelesenen Dokumenten nicht beschrieben. Ein gleichwertiger Nachweis durch lokales `mypy --strict` im CI ist daher `(unbelegt)` (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/strict-typing/).
- Es ist nicht belegt, ob ein `types-maxcube`-Paket auf PyPI existiert `(unbelegt)` (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/strict-typing/).

## KQ4: Welche aktuellen Action-/Service-Muster fehlen in ha-maxcube?

### Takeaway

- Die offizielle Praxis ist 2025/2026 deutlich weitergezogen: Actions gehören in `services.py` in eine `@callback`-Funktion `async_setup_services(hass)`, Entity-Actions werden über `service.async_register_platform_entity_service` registriert, und sicherheitsrelevante Actions über `async_register_admin_service` (Abruf 2026-11-27: https://developers.home-assistant.io/docs/dev_101_services; https://developers.home-assistant.io/blog/2025/09/25/entity-services-api-changes/).
- ha-maxcube registriert seine Actions direkt in `__init__.py::async_setup` und die Entity-Actions in `climate.py::async_setup_platform`; das ist funktional, aber nicht mehr der empfohlene Stand (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\custom_components\maxcube_local\__init__.py`; `...\climate.py`).

### Cited Findings

- Actions sind in `async_setup` zu registrieren, nicht in `async_setup_entry` oder einer Plattform; eine UI-only-Integration braucht dazu `CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)` (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/action-setup/).
- Pylint warnt bei Registrierung außerhalb von `services.py` (`home-assistant-action-registered-outside-services-module`) und bei falscher Signatur von `async_setup_services` (`home-assistant-invalid-setup-services`) (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/action-setup/).
- Für Config-Entry-Ziele gibt es `service.async_get_config_entry`, für Geräte `service.async_get_device_and_config_entry`; für Entity-Ziele `service.async_register_platform_entity_service`. Man soll `entity_id`/`device_id`/`area_id` nicht selbst aus `call.data` auflösen, weil `exclude`-Blöcke sonst übergangen werden; Ziele sollen required sein (Abruf 2026-11-27: https://developers.home-assistant.io/docs/dev_101_services).
- Die alte API `platform.async_register_entity_service` soll in die neue Helper-API migriert werden, damit das Laden nicht von Plattform-Setup abhängt (Abruf 2026-11-27: https://developers.home-assistant.io/blog/2025/09/25/entity-services-api-changes/).
- Actions, die Konfiguration ändern oder Sicherheitsimplikationen haben, sollen mit `async_register_admin_service` aus `homeassistant.helpers.service` registriert werden (Abruf 2026-11-27: https://developers.home-assistant.io/docs/dev_101_services).
- Namen und Beschreibungen stehen in `strings.json` unter `services`; Icons stehen in `icons.json` unter `services` (Abruf 2026-11-27: https://developers.home-assistant.io/docs/dev_101_services).
- `SupportsResponse.ONLY` ist für reine Rückgabe-Actions, `OPTIONAL` für Actions mit Wirkung und optionaler Antwort; Fehler sind Exceptions mit übersetzter `ServiceValidationError`/`HomeAssistantError` (Abruf 2026-11-27: https://developers.home-assistant.io/docs/dev_101_services).
- Lokal: `reconnect` und `copy_schedule` werden in `hass.services.async_register` in `__init__.py` registriert, `reconnect` mit optionalem `entry_id` statt required `config_entry_id`; `_maxcube_device` löst Entity-IDs selbst über den Entity Registry auf (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\custom_components\maxcube_local\__init__.py`).
- Lokal: `get_schedule` (`SupportsResponse.ONLY`) und `set_schedule` (`OPTIONAL`) werden über `platform.async_register_entity_service` in `climate.py` registriert (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\custom_components\maxcube_local\climate.py`).
- Lokal: `services.yaml` beschreibt Ziele und Felder, `strings.json` enthält `services`-Namen/Beschreibungen und `exceptions`; `icons.json` enthält nur `entity`-Icons, keinen `services`-Bereich (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\custom_components\maxcube_local\services.yaml`; `...\strings.json`; `...\icons.json`).
- Seit 2025-10 werden Action-Übersetzungen nicht mehr in WebSocket `get_services`/REST `/api/services` ausgeliefert; die altentexte aus `services.yaml` bleiben dort (Abruf 2026-11-27: https://developers.home-assistant.io/blog/2025/10/24/service-web-api-changes/).

### Inferences

- Konkrete Verbesserung 10: Neue `services.py` mit `@callback def async_setup_services(hass)` anlegen, alle vier Actions dorthin verlagern und aus `async_setup` aufrufen; zugleich `CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)` ergänzen (Begründung: https://contributors.home-assistant.io/core/quality-scale/action-setup/, Abruf 2026-11-27).
- Konkrete Verbesserung 11: `get_schedule`/`set_schedule` auf `service.async_register_platform_entity_service` umstellen und `reconnect`/`copy_schedule` auf required `config_entry_id` bzw. offizielle Entity-Ziel-Auflösung umbauen; das beseitigt die selbstgebaute Registry-Auflösung (Begründung: https://developers.home-assistant.io/docs/dev_101_services, Abruf 2026-11-27).
- Konkrete Verbesserung 12: `icons.json` um einen `services`-Block mit Icons für `reconnect`, `get_schedule`, `set_schedule`, `copy_schedule` ergänzen (Begründung: https://developers.home-assistant.io/docs/dev_101_services, Abruf 2026-11-27).
- Konkrete Verbesserung 13: Sollte das in der Wiki skizzierte MAX!-Anlernen (`N:`) als Action umgesetzt werden, diese als Admin-Action registrieren; die Pairing-Änderung ist vergleichbar mit den Admin-Services aus dem welock-Review (lokal, Stand 2026-11-27: `[workspace]\SecondBrain\wiki\fragen\2026-11-22-maxcube-pairing-in-integration.md`; `...\wiki\projekte\welock-bluetooth.md`; Begründung für Admin-Prinzip: https://developers.home-assistant.io/docs/dev_101_services, Abruf 2026-11-27).

### Gaps

- Es ist nicht belegt, dass Pylint mit den genannten Regeln im CI läuft; der lokale Lint-Job nutzt nur Ruff, `node --check` und Xenon (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\.github\workflows\tests.yml`) `(unbelegt)`.
- Es ist nicht belegt, ob `copy_schedule` mit den neuen Ziel-Helpern dieselbe `SupportsResponse.ONLY`-Antwortstruktur behält `(unbelegt)` (Begründung: https://developers.home-assistant.io/docs/dev_101_services, Abruf 2026-11-27).

## KQ5: Welche Gold-/Silber-Praktiken sind vorhanden und wo bleiben Lücken?

### Takeaway

- Diagnostics, Repairs, Reconfigure-Flow, Entity-Translations und Identität über Seriennummer sind in ha-maxcube bereits substanziiert umgesetzt und folgen den offiziellen Gold-Regeln (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\custom_components\maxcube_local\`; Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/rules/).
- Die klaren Lücken liegen in der Testform: Offiziell gilt >95 % Coverage **pro Modul** und ein Testfile pro Integrationsdatei; lokal wird nur ein Gesamt-Floor geprüft und es gibt keinen `test_diagnostics.py` (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/test-coverage/; lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\.github\workflows\tests.yml`; `[workspace]\ha-maxcube\tests_ha\`).

### Cited Findings

- Diagnostics: `diagnostics.py` mit `async_get_config_entry_diagnostics` oder `async_get_device_diagnostics`; sie dürfen keine Passwörter, Tokens, Koordinaten oder personenbezogenen Daten enthalten; `async_redact_data` ersetzt gelistete Keys auch verschachtelt; Output sollte per Snapshot getestet werden (Abruf 2026-11-27: https://contributors.home-assistant.io/core/integrations/diagnostics/; https://contributors.home-assistant.io/core/quality-scale/diagnostics/).
- Lokal redigiert `TO_REDACT` die Keys `host`, `cube_serial`, `serial`, `name`, `room`, `title`, `unique_id`; der Output enthält entry data, Optionen, Cube-Firmware, Duty Cycle, freie Slots, Poll-Statistik und Geräteflags (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\custom_components\maxcube_local\diagnostics.py`).
- Repairs: Issues müssen aktionsfähig sein; ein reiner „etwas ist falsch“-Hinweis ohne Handlungsmöglichkeit ist unzulässig (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/repair-issues/).
- Lokal existieren Repairs für niedrigen Akku, Gerätefehler, sechs Stunden unreachable Cube, Duty Cycle ≥90 % und fehlende `M:`-Nachricht; die `M:`-Nachricht nennt konkrete Schritte (Strom 10 s trennen bzw. MAX!-Software) (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\custom_components\maxcube_local\issues.py`; `...\strings.json`).
- `async_step_reconfigure` ist die offizielle Gold-Regel, um Host/IP eines Eintrags ohne Entfernen zu ändern (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/reconfiguration-flow/); lokal ist er implementiert, inklusive Abbruchgrund `wrong_cube` und Schutz gegen Übernahme eines fremden Cubes (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\custom_components\maxcube_local\config_flow.py`).
- Entity-Namen sollen über `translation_key` aus `strings.json` kommen; das setzt `has_entity_name = True` voraus (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/entity-translations/); lokal nutzen Buttons, Sensoren, Binary Sensoren und Climate `translation_key`, `climate` mit `_attr_name = None` (lokal, Stand 2026-11-27: `...\strings.json`; `...\climate.py`).
- Ein vom Nutzer vergebener Gerätename steht in `name_by_user` und hat Vorrang vor dem Integrationsnamen (Abruf 2026-11-27: https://developers.home-assistant.io/docs/entity_registry_index); der lokale Coordinator überschreibt Gerätenamen nur, wenn `name_by_user is None` (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\custom_components\maxcube_local\coordinator.py`).
- Silver verlangt >95 % Coverage **in jedem Modul**; die offizielle Test-Anleitung empfiehlt ein Testfile pro Integrationsdatei, Tests über öffentliche HA-Interfaces, Mocking der Bibliothek statt von HA und Syrupy-Snapshots für Diagnostics (Abruf 2026-11-27: https://contributors.home-assistant.io/core/quality-scale/test-coverage/; https://contributors.home-assistant.io/core/development/tests/).
- Lokal decken `tests/` und `tests_ha/` die Dateien `test_card.py`, `test_climate_hvac_action.py`, `test_climate_temperature.py`, `test_identity.py`, `test_integration.py` ab; der CI prüft `--cov-fail-under=95` über den kombinierten Lauf, nicht pro Modul (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\tests_ha\`; `[workspace]\ha-maxcube\.github\workflows\tests.yml`).

### Inferences

- Konkrete Verbesserung 14: `tests_ha/test_diagnostics.py` mit Snapshot-Test ergänzen und regelmäßig von Hand auf Redaktion prüfen — das ist die einzige in den offiziellen Diagnostics-Docs genannte Testform (Begründung: https://contributors.home-assistant.io/core/integrations/diagnostics/, Abruf 2026-11-27).
- Konkrete Verbesserung 15: Coverage-Gate von „Gesamt ≥95 %“ auf „jedes Modul >95 %“ umstellen und Testfiles nach dem Muster `test_<modul>.py` ergänzen (Begründung: https://contributors.home-assistant.io/core/quality-scale/test-coverage/, Abruf 2026-11-27).
- Konkrete Verbesserung 16: Die Identitätslogik (Seriennummer, `name_by_user`, Reconfigure-Schutz) unverändert lassen; sie entspricht exakt den Mustern aus zte-h186 und den offiziellen Erwartungen (lokal, Stand 2026-11-27: `[workspace]\SecondBrain\wiki\projekte\zte-h186.md`; Abruf 2026-11-27: https://developers.home-assistant.io/docs/entity_registry_index).

### Gaps

- Es ist nicht belegt, dass ein Device-Diagnostics-Existiert; laut offizieller Doku ist das aber optional und der Konfig-Entry-Report reicht (Abruf 2026-11-27: https://contributors.home-assistant.io/core/integrations/diagnostics/) `(unbelegt)`.
- Es gibt keinen Beleg, dass die 96,4 % tatsächlich **pro Modul** über 95 % liegen; die lokale Angabe steht nur im Kommentar der `quality_scale.yaml` (lokal, Stand 2026-11-27: `...\quality_scale.yaml`) `(unbelegt)`.

## KQ6: Welche HACS-, CI- und Test-Infrastruktur-Muster sind belegt?

### Takeaway

- Die vorhandenen CI-Workflows (`validate.yml` mit Hassfest + hacs/action, `tests.yml` mit Ruff/Tests/mypy, `release-zip.yml` bei `v*`-Tags) decken die Kern-CD-Praktiken ab (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\.github\workflows\`).
- Ein konkreter, belegter Aktualisierungsbedarf ist das Test-Framework: `pytest-homeassistant-custom-component` gilt laut eigenem README als broken; Nachfolger ist `pytest-homeassistant` aus dem Core-Repo (Abruf 2026-11-27: https://github.com/MatthewFlamm/pytest-homeassistant-custom-component; https://github.com/home-assistant/core/tree/dev/packages/pytest-homeassistant).

### Cited Findings

- `hacs/action` ist die offizielle „Repository validator action for HACS"; `action.yml` definiert die Inputs `ignore`, `category` (required), `repository`, `comment`, `github_token` (Abruf 2026-11-27: https://raw.githubusercontent.com/hacs/action/main/action.yml; https://github.com/hacs/action).
- Die Default-Liste verlangt HACS Action ohne Errors/Ignores und Hassfest für Integrationen (Abruf 2026-11-27: https://hacs.xyz/docs/publish/include/); der lokale `validate.yml` nutzt `home-assistant/actions/hassfest` und `hacs/action` mit `category: integration` ohne `ignore` (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\.github\workflows\validate.yml`).
- `release-zip.yml` läuft bei Tags `v*` und delegiert an eine zentrale Workflow-Datei mit `domain: maxcube_local`; das passt zum `zip_release`/`filename`-Paar in `hacs.json` (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\.github\workflows\release-zip.yml`; `...\hacs.json`).
- Das README von `pytest-homeassistant-custom-component` erklärt: Core bietet jetzt `pytest-homeassistant`, das alte Paket ist broken, Custom-Component-Entwickler sollen wechseln (Abruf 2026-11-27: https://github.com/MatthewFlamm/pytest-homeassistant-custom-component).
- Das neue Paket verlangt `uv pip install pytest-homeassistant`, pytest-Optionen `asyncio_mode = "auto"`, `asyncio_default_fixture_loop_scope = "function"`, `addopts = "-p no:respx"`, `pythonpath = ["."]`, `testpaths = ["tests"]`; Importe wechseln von `pytest_homeassistant_custom_component` zu `pytest_homeassistant`, `enable_custom_integrations` entfällt (Abruf 2026-11-27: https://github.com/home-assistant/core/tree/dev/packages/pytest-homeassistant).
- Der lokale CI installiert derzeit `pytest-homeassistant-custom-component`, in der Matrix zusätzlich eine historisch gepinnte Mindestversion `0.13.220`, und nutzt `pytest -c tests_ha/pytest.ini` (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\.github\workflows\tests.yml`).
- Das Wiki hält für tsun fest: `pytest-homeassistant==2026.11.2`, 61 Tests, 76 % Coverage, CI-Gates `test`/`hacs`/`hassfest` grün (lokal, Stand 2026-11-27: `[workspace]\SecondBrain\wiki\projekte\tsun.md`).
- Das Wiki hält für die GitHub-Audit-Frage Dependabot, CodeQL und Required-Checks als bewährte Muster fest (lokal, Stand 2026-11-27: `[workspace]\SecondBrain\wiki\fragen\2026-11-25-github-security-quality-audit.md`); lokal existiert zusätzlich `codeql.yml` (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\.github\workflows\codeql.yml`).

### Inferences

- Konkrete Verbesserung 17: `pytest-homeassistant-custom-component` durch `pytest-homeassistant` ersetzen, Importe umstellen, die veraltete `0.13.220`-Pin entfernen und die empfohlenen pytest-Optionen übernehmen; die Mindest-HA-Version `2025.3.0` bleibt dabei als Release-Property in `hacs.json` (Begründung: https://github.com/home-assistant/core/tree/dev/packages/pytest-homeassistant, Abruf 2026-11-27).
- Konkrete Verbesserung 18: Den mypy-CI-Schritt mit Verbesserung 7 auf `--strict` heben, damit die Platinum-Regel nicht nur in der YAML behauptet wird (Begründung: https://contributors.home-assistant.io/core/quality-scale/strict-typing/, Abruf 2026-11-27).
- Konkrete Verbesserung 19: Die vorhandenen `hacs`/`hassfest`-Jobs unverändert lassen — sie entsprechen genau den Default-Anforderungen ohne `ignore` (Begründung: https://hacs.xyz/docs/publish/include/, Abruf 2026-11-27).

### Gaps

- Es ist nicht belegt, ob Dependabot und Required Checks im Repo tatsächlich aktiv sind; CodeQL-Datei und Wiki-Muster sind vorhanden, aber kein direkter Nachweis `(unbelegt)` (lokal, Stand 2026-11-27: `[workspace]\ha-maxcube\.github\`; `...\wiki\fragen\2026-11-25-github-security-quality-audit.md`).
- Es ist nicht belegt, wie das Release-Asset `maxcube_local.zip` aktuell erzeugt wird; die Workflow-Delegation verweist auf ein externes Repo `(unbelegt)` (lokal, Stand 2026-11-27: `...\.github\workflows\release-zip.yml`).

## KQ7: Welche Muster aus Daniels SecondBrain übertragen sich direkt auf ha-maxcube?

### Takeaway

- ha-maxcube übernimmt bereits zwei zentrale Wiki-Muster: Identität über Seriennummer statt IP und Diagnostics-Redaktion (wie zte-h186) sowie Domain-Trennung zum Core-Legacy-Integration (wie welock nach Frenck-Review) (lokal, Stand 2026-11-27: `[workspace]\SecondBrain\wiki\projekte\zte-h186.md`; `...\wiki\fragen\2026-11-24-hacs-review-welock-domain-und-cache.md`; Abruf 2026-11-27: https://raw.githubusercontent.com/home-assistant/core/dev/homeassistant/components/maxcube/manifest.json).
- Noch offen sind das Admin-Service-Muster aus dem welock-Review (für künftige Pairing-Action), das Spendenlink-Konzept und die konsequente Test-Paket-Migration aus tsun (lokal, Stand 2026-11-27: `[workspace]\SecondBrain\wiki\konzepte\spendenlinks.md`; `...\wiki\projekte\welock-bluetooth.md`; `...\wiki\projekte\tsun.md`).

### Cited Findings

- welock-bluetooth: Quality Gold, Domain `welock_ble` nach Frenck-Review, Cache nur bei aktivem Offline-Unlock, Admin-Services `welock_ble.import_commands`/`clear_commands`, HACS-PR #14219 am 26.11.2026 approved und gemergt, offene Platinum-Regel `strict-typing` (lokal, Stand 2026-11-27: `[workspace]\SecondBrain\wiki\projekte\welock-bluetooth.md`).
- Das Review verlangte Domain, Ordner, Manifest, Services, Gerätekennung, Diagnose und Zip-Pfade konsistent umzustellen; Domain-Konflikte sind real, hier liegt `maxcube_local` neben dem Core-Domain `maxcube` (lokal, Stand 2026-11-27: `[workspace]\SecondBrain\wiki\fragen\2026-11-24-hacs-review-welock-domain-und-cache.md`; Abruf 2026-11-27: https://raw.githubusercontent.com/home-assistant/core/dev/homeassistant/components/maxcube/manifest.json).
- zte-h186: Identität über Seriennummer statt Adresse, nutzergewählter Titel bleibt erhalten, Diagnostics ohne Identifikatoren, Config-/Reconfigure-/Options-/Reauth-Flow, Repair-Hinweis bei unreachable Modem auf Roadmap (lokal, Stand 2026-11-27: `[workspace]\SecondBrain\wiki\projekte\zte-h186.md`).
- tsun: `entry.runtime_data`, `PARALLEL_UPDATES`, Device-Remove-Hook, Diagnostics-Redaktion von MQTT-Host/-Benutzer/-Passwort/Unique-ID; bewusst offen: Unique-ID-Migration, vollständiger Reconfigure-Flow, Repairs als Regelpflicht, `quality_scale`-Deklaration ohne `quality_scale.yaml`, Mindestversion im CI (lokal, Stand 2026-11-27: `[workspace]\SecondBrain\wiki\projekte\tsun.md`).
- Spendenlinks: Buy Me a Coffee zusätzlich zum PayPal-Pool-Link soll in die HACS-Integrationen eingebaut werden; Stand 22.11.2026 offen, keine Repositories verändert (lokal, Stand 2026-11-27: `[workspace]\SecondBrain\wiki\konzepte\spendenlinks.md`).
- ha-maxcube: v1.8.6 vom 25.11.2026, PR #46, Commit `32743ce`, Asset 90.149 Byte; offen ist eine Sollwert-Abweichung nach HA-Neustart mit ungeklärter Ursache (lokal, Stand 2026-11-27: `[workspace]\SecondBrain\wiki\projekte\ha-maxcube.md`).
- Pairing (`N:`) ist laut Wiki technisch machbar als eigenes Protokollfeature, nicht als Ergänzung zur vorhandenen Bibliothek; der Live-Test am 22.11. war für `n:` nicht aussagekräftig, später `N:`-Tests meldeten Geräte (lokal, Stand 2026-11-27: `[workspace]\SecondBrain\wiki\fragen\2026-11-22-maxcube-pairing-in-integration.md`).

### Inferences

- Konkrete Verbesserung 20: Das welock-Muster auf ha-maxcube anwenden: jede künftige destruktive oder konfigurationsnahe Action (insbesondere Pairing) als Admin-Action registrieren und in `services.yaml`/`strings.json` dokumentieren (Begründung: https://developers.home-assistant.io/docs/dev_101_services, Abruf 2026-11-27).
- Konkrete Verbesserung 21: Die in tsun bewusst offenen Punkte bei ha-maxcube nicht nachholen — `quality_scale.yaml`, Reconfigure-Flow, Repairs und Device-Remove-Hook sind hier bereits vorhanden (lokal, Stand 2026-11-27: `[workspace]\SecondBrain\wiki\projekte\tsun.md`; `...\ha-maxcube\custom_components\maxcube_local\quality_scale.yaml`).
- Konkrete Verbesserung 22: Das Spendenlink-Konzept in README/FUNDING von ha-maxcube umsetzen, sobald die Vorgabe umgesetzt werden soll; es ist eine Konvention, keine HACS-Regel (lokal, Stand 2026-11-27: `[workspace]\SecondBrain\wiki\konzepte\spendenlinks.md`).

### Gaps

- Es gibt keine offizielle HACS- oder HA-Regel, die Spendenlinks verlangt; die Vorgabe ist rein projektintern `(unbelegt)` (lokal, Stand 2026-11-27: `[workspace]\SecondBrain\wiki\konzepte\spendenlinks.md`; Abruf 2026-11-27: https://hacs.xyz/docs/publish/integration/).
- Es ist nicht belegt, ob die Sollwert-Abweichung nach Neustart mit dem Reconfiguration-/Snapshot-Verhalten zusammenhängt `(unbelegt)` (lokal, Stand 2026-11-27: `[workspace]\SecondBrain\wiki\projekte\ha-maxcube.md`).

# Runbook: Raumzuordnung und Funkaufträge (MAX! Cube)

Dies ist eine **Betriebsanleitung**, kein Code-Fix. Sie beschreibt, wie die
Antworten des Cube ausgewertet werden, wenn ein Befehl offenbar das falsche
Zimmer erreicht. Allein durch dieses Dokument wird nichts an der Hardware
geändert.

## Vor mehreren Raumänderungen

Warte **mindestens 60 Sekunden** zwischen Befehlen, die verschiedene Räume
ändern. Sechs Raumwechsel im Abstand von 15 Sekunden führten auf einem System zu
Übersprechen, ein einzelner Wechsel nicht. Die Ursache ist unbekannt; daher ist
dies eine Betriebsregel und kein behaupteter Fix. Die Integration reiht weder
Befehle noch sendet sie erneut — die Warteschlange gehört dem Cube, der aber
keine Länge darüber meldet.

## Erst beobachten, dann vermuten

1. Lade unter **Diagnose** des Integrationseintrags ⋮ → „Diagnostics herunterladen“.
2. Prüfe `cube.queue_status`, `cube.pending_telegrams`,
   `cube.rejected_commands` und `telegram_observation`. Die `S:`-Antwort des
   Cube lautet `S:<Funkauslastung hex>,<Ergebnis>,<freie Plätze hex>` und
   enthält **keine** Warteschlangenlänge.
   - `queue_status.status = 1`: der Cube hat einen Befehl **verworfen**. Die
     Integration schreibt in diesem Fall eine Warnung.
   - `queue_status.duty_cycle = 100`: das Funkbudget ist aufgebraucht, Befehle
     werden abgelehnt.
   - `queue_status.free_memory_slots`: vom Cube gemeldete freie Speicherplätze.
   - `pending_telegrams`: von Home Assistant gesendete Telegramme, für die noch
     keine `L:`-Antwort kam. Das ist **keine** Warteschlangenlänge des Cube
     und **kein** Beweis, dass ein Sollwert angekommen ist.
    - `m_message_missing = true` (intern) bzw. mehrere Abfragen ohne lesbares
      `M:`: die automatische Registry-Bereinigung ist angehalten (siehe nächster
      Abschnitt).
3. Erst danach entscheiden: verworfener Befehl, überlastetes Funk oder falsches Zimmer.

## Unverlässliche Geräteliste: automatische Bereinigung pausiert

Ein unvollständiges `M:`-Fragment, eine leere oder eine unlesbare Nachricht setzt intern `m_message_missing`. Seit 1.9.14 können C/L-Adressen konservative Geräteobjekte erzeugen, wenn C/L weiterhin Daten liefern; sind auch C/L leer, kann keine Geräteliste rekonstruiert werden. Seit 1.9.2 wartet die automatische Registry-Bereinigung deswegen auf eine vollständige Geräteliste: Solange das Flag gesetzt ist, werden keine Geräte automatisch aus Home Assistant entfernt. Ein Gerät, das der Cube tatsächlich nicht mehr meldet, kann in dieser Zeit weiterhin manuell gelöscht werden (**Einstellungen → Geräte & Dienste → Gerät → ⋮ → Löschen**). Nach drei aufeinanderfolgenden vollständigen `M:`-Abfragen mit identischer Geräteliste entfernt die Integration nicht mehr gemeldete Geräte wieder automatisch. Seit 1.9.4 baut eine vollständige `M:`-Nachricht die Geräteliste neu auf, statt Geräte anzuhängen; Fragmente verändern die Liste nicht und bestehende Liveobjekte behalten ihre `L:`-Werte.

Der Reparaturhinweis *MAX! Cube liefert keine Geräteliste* erscheint ab drei Abfragen ohne lesbares `M:` und verschwindet mit der nächsten vollständigen `M:`. Der Diagnosebericht zeigt `cube.m_message_missing` (aktueller Zustand), `polls.m_missing_polls` (aufeinanderfolgende Abfragen ohne lesbares `M:`) und `polls.m_stable_polls` (aufeinanderfolgende vollständige Abfragen mit identischer Geräteliste, höchstens 3).

**Die Ursache des Falls aus Diskussion #53 ist weiter unbelegt.** Die Pause der Bereinigung verhindert nur, dass eine teilweise gelesene Liste noch gekoppelte Thermostate löscht; sie erklärt den gemeldeten Fall nicht.

## `C:` mit `M:` nach Neustart oder Programmwechsel vergleichen

Jedes Thermostat speichert seinen Raumcode in der `C:`-Antwort; der Cube listet
die Räume in der `M:`-Antwort. Das sind zwei verschiedene Quellen. Auf einem
System wichen fünf von neun Geräten ab (25.11.2026); eine Korrektur per `0x22` war dort
erfolgreich, ihre Stabilität nach Cube-Neustart oder Wochenprogrammwechsel ist
**nicht verifiziert**. Die Prüfung vom 04.12.2026 auf demselben System fand **keine**
Abweichung (0 von 9).

Methode (nur lesend, keine Befehle senden):

1. Öffne **eine** kurze Verbindung zum Cube (`<cube-ip>`, TCP-Port 62910). Lies nur, was der Cube
   beim Verbinden sendet: `H:`, `M:` und je ein `C:` pro Gerät. Sende nichts.
2. Schließe die Verbindung. Warte **mindestens 30 Sekunden**, bevor du eine weitere Verbindung öffnest,
   denn der Cube nimmt nur einen Client an und die MAX!-App braucht ihn ebenfalls.
3. Dekodiere pro Gerät die `C:`-Nutzlast und lies **Byte 5** (Raumcode). Vergleiche den Wert mit den
   Raum-IDs der `M:`-Liste. Halte Geräte in geteilten Notizen nur mit einem Platzhalter wie `<serial>` fest.
4. Jede Abweichung ist ein zu prüfender Befund, noch keine Ursache. Erst danach, falls nötig, das Gerät
   mit der MAX!-Software korrigieren und den Vergleich wiederholen. Die Korrektur darf nicht als dauerhaft
   verifiziert gelten.
5. Ändere die Adressierung wegen einer Abweichung allein **nicht**. Sollwertbefehle adressieren das einzelne
   Gerät (Flag `00`). Das frühere Gruppen-Flag `04` hat Thermostate anderer Räume verstellt; siehe
   `ENGINEERING.md`, Abschnitt 11.

Wiederhole die Prüfung nach einem Cube-Neustart oder einem Wochenprogramm-Schreiben. Veröffentliche
in Issues oder Pull Requests niemals Geräte-IDs, Funkadressen, IP-Adressen oder Seriennummern.

Die Integration liest Raum-IDs aus `M:` und schreibt **keine** `C:`-Codes. Ein
Werksreset (`a:`) wird bewusst nicht angeboten.

## Verlust des Funkstatus: mehrere Thermostate gleichzeitig

Selten meldet der Cube den Funkstatus aller Heizkörperthermostate im selben Abruf als verloren. Die
Integration schreibt dann eine Warnung ins Log und zeigt den Reparaturhinweis *MAX! Cube hat den
Funkstatus mehrerer Thermostate verloren*. Die Ursache liegt im Cube und ist noch nicht bekannt; die
Integration behebt sie nicht und ändert keinen Sollwert. Die Beobachtungen stehen in `ENGINEERING.md`,
Abschnitt 13.

Was zu tun ist:

1. Prüfen Sie jedes Thermostat von Hand, am Gerät oder in der MAX!-Software: Anzeige, Ventil und
   Sollwert. In den beobachteten Fällen meldete der Cube die Thermostate im Automatikmodus mit einem
   Sollwert von 0 °C.
2. Stellen Sie die Sollwerte bei Bedarf neu ein. Die Integration stellt sie nicht wieder her.
3. Warten Sie, bis der Hinweis verschwindet. Er verschwindet von selbst, sobald alle Geräte wieder
   ihren Funkstatus melden.
4. Schweigt der Cube länger als 30 Minuten, starten Sie ihn am Gerät neu: Netzteil 10 Sekunden lang
   trennen. Die Integration startet den Cube nicht neu.
5. Für einen Supportfall notieren Sie den Zeitpunkt der Warnung und den Diagnosebericht. Adressen und
   Seriennummern werden dafür nicht gebraucht.

## Weiterhin offen

- Die Ursache von Sollwert-Abweichungen nach einem Home-Assistant-Neustart und des in Diskussion #53 gemeldeten Falls; die Registry-Pause seit 1.9.2 ist eine Schutzmaßnahme, keine geklärte Ursache.
- Keine offene Isttemperatur-Parserkante: Heizkörperthermostate liefern den 9-Bit-Wert nur, wenn der Cube ihn in einem `L:`-Frame mitsendet (häufig nach Ventil-/Sollwerttätigkeit); 0 bedeutet fehlend/nicht mitgeliefert. Die Integration erfindet keine Temperatur.
- Port 62910 verweigert nach Pairing-/Metadatensitzungen Verbindungen (Ping und
  UDP-Discovery funktionieren). Die Integration zeichnet Fehlversuche mit
  Backoff in den Diagnostics auf, behauptet aber keinen Fix.
- Die genaue Duty-Cycle-Grenze und die Stabilität der `0x22`-Korrektur.
- Die Bedeutung des zweiten der 13 Wochenprogramm-Slots („7 + 6").

Nichts davon gilt als gelöst. Bekannte Grenzen stehen in `ENGINEERING.md`.

## Live-M/C/L-Wiederherstellung (v1.9.14)

1. Nur einen Cube-TCP-Client gleichzeitig nutzen. Während Pairing und Metadaten-Wiederherstellung keine parallelen HA-/MAX!-Abrufe.
2. Das gemerkte M-Layout nur mit der serialgebundenen Begleit-App und gültigem Cache wiederherstellen; kein Metadaten-Schreiben bei unbekanntem Cube.
3. Inclusionfenster in der MAX!-Software öffnen, wenn ein Gerät neu gemeldet werden muss. Eine gefundene Adresse ist ein live N:-Ergebnis, keine Aussage über die gesamte Liste.
4. Nach dem Pairing mindestens 60 s warten und H/M/C/L einmal vollständig lesen. Recovery gilt erst mit lesbarer M-Liste oder nutzbarem C/L-Fallback plus HA-Climate-Entitäten.
5. Sollwert, Zeitplan und Ventil nur aus dem Cube-Snapshot übernehmen. Einen fehlenden 9-Bit-Heizkörper-Istwert als unbekannt belassen.
6. Mindestens zwei aufeinanderfolgende Abrufe verifizieren. Bei Timeout oder unlesbarem M die gemerkte Liste erhalten und die automatische Registry-Bereinigung pausieren.
7. v1.9.14 erst installieren, wenn der HACS-Repository-Cache die neue Release-ZIP erkannt hat.

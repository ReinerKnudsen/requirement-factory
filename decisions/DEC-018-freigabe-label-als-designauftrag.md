# DEC-018 Das Freigabe-Label beauftragt den Requirements Designer

- Typ: methodisch, organisatorisch.
- Status: angenommen.
- Geltungsbereich: Feature-Vorgang, Rollengrenze zwischen Analyst und Requirements Designer, Phasenlabels, Dispatcher und GitHub-Workflow der Factory.
- Entscheidungsdatum: 19. Dezember 2026.
- Erfasst am: 19. Dezember 2026.
- Entscheidende Person: Nutzer dieser Factory (RE).
- Quelle der Entscheidung: Lern-Session vom 19. Dezember 2026 und Entscheidungen im Projektchat; festgehalten in Issue 13 des früheren Repositorys.
- Verwandte Unterlagen: [requirement-factory.md](../requirement-factory.md), [feature-vorgang.md](../feature-vorgang.md), [label-automatisierung.md](../label-automatisierung.md).
- Vorgänger: ersetzt die bestätigte Präzisierung vom 15. Dezember 2026 „Ein Label oder eine Konzeptbestätigung ist kein Designauftrag“ (Abschnitt „Konzeptarbeit und einzelner Requirements-Design-Auftrag“ in `requirement-factory.md`, Festlegung in `memory.md`). Die damalige Begründung bleibt dort im Verlauf nachvollziehbar.

## Kontext und Entscheidungsfrage

Bisher musste der Analyst nach dem Konzeptabgleich getrennt und wörtlich um einen Requirements-Design-Auftrag für genau ein Konzept bitten. Ein Label galt ausdrücklich nicht als Auftrag. Das schützte vor ungewollter PBI-Arbeit, machte aber einen automatischen Start des Requirements Designers unmöglich: Es gab kein eindeutiges, maschinell erkennbares Ereignis. Beim Durchgehen der Factory zeigte sich, dass der RE den Designer bereits als automatisch startenden Worker erwartet hatte.

Die Frage war: Welches sichtbare Ereignis beauftragt den Requirements Designer, und wie bleibt klar, auf welchem Stand er arbeitet?

## Entscheidung

1. **Freigabe-Label als Auftrag.** Setzt ein Mensch das Label `RE-Umfang-bestaetigt` an einem Feature-Issue, ist das Feature fachlich abschließend geklärt und zur Ausarbeitung freigegeben. Das ist der Auftrag an den Requirements Designer für das ganze Feature: PBIs, Akzeptanzkriterien und Abhängigkeiten. Eine zusätzliche Freigabefrage entfällt. Es wird kein neues Label eingeführt; `RE-Umfang-bestaetigt` bekommt diese Bedeutung.
2. **Nur der RE setzt das Label.** Der Analyst setzt `RE-Umfang-bestaetigt` nie selbst. Ein vom Bot gesetztes Label startet nichts.
3. **Ein Feature, ein Konzept.** Enthält ein Feature mehrere voneinander unabhängige Konzepte, wird es entweder in mehrere Feature-Issues geteilt, oder die Freigabe kommt erst, wenn alle Konzepte geklärt sind. Der Analyst schlägt die Teilung aktiv vor.
4. **Referenzierbarer Stand.** Beim Start hält der Dispatcher den freigegebenen Stand fest: Er legt die Issue-Beschreibung mit Issue-Version, Freigabe-Ereignis und Main-Commit als Datei `freigaben/feature-<Nummer>-<Ereignis>.md` im Branch des Designers ab und committet sie. Spätere Änderungen am Issue gehören nicht stillschweigend zum Auftrag.
5. **Klärung zwischen den Rollen ohne den RE.** Der Designer entscheidet reine Formulierungs- und Schnittfragen selbst und hält sie als Annahmen fest. Bei Unklarheiten im Konzept fragt er den Analysten im Issue (erste Zeile „Rückfrage des Requirements Designers an den Analysten“, Fragen mit IDs `D<Runde>.<Nr>`). Das startet automatisch den Analysten, der aus dem freigegebenen Konzept antwortet, ohne es zu ändern. Seine Antwort startet automatisch wieder den Designer. Ohne menschlichen Beitrag dazwischen sind höchstens drei solche Runden möglich.
6. **Fachliche Entscheidungen gehen an den RE.** Braucht eine Frage eine fachliche Entscheidung (neue Pflicht, anderer Umfang, widersprüchliche Regeln, Priorität), stellt der Designer oder der Analyst sie dem RE mit Fragen-ID `F<Runde>.<Nr>` und setzt die Phase zurück auf `RE-Analyse`. Der Analyst arbeitet die Antworten ein; danach gibt der RE erneut mit `RE-Umfang-bestaetigt` frei. Der Designer setzt dann auf seinem bisherigen Branch fort.

Beispiel: Ein Feature „Retouren online anmelden“ ist geklärt. Der RE setzt `RE-Umfang-bestaetigt`. Der Designer startet, legt die Freigabedatei ab und schreibt PBIs. Ihm fällt auf, dass das Konzept die Frist „14 Tage“ nennt, aber nicht sagt, ab wann sie zählt. Steht das im Domänenmodell, beantwortet der Analyst die Rückfrage D1.1 mit Fundstelle. Steht es nirgends, ist das eine fachliche Entscheidung: Der RE bekommt die Frage F3.1.

## Begründung und betrachtete Alternativen

Der RE will, dass ein geklärtes Feature ohne weitere Handgriffe in die Ausarbeitung geht, und dass die Worker Rückfragen untereinander klären, statt ihn mit Fragen zu belasten, die das Konzept schon beantwortet. Ein Label ist für alle Beteiligten im Tracker sichtbar und als Ereignis mit Verfasser und Zeitpunkt maschinell prüfbar.

Betrachtet wurden:

- **Ein neues Label „Approved“.** Verworfen, weil `RE-Umfang-bestaetigt` an derselben Stelle im Ablauf steht und ein weiteres Label die Phasenlogik verkompliziert hätte.
- **Freigabe je Konzept statt je Feature.** Verworfen, weil ein Label am Issue nur das ganze Feature meinen kann. Mehrere Konzepte werden stattdessen geteilt oder gemeinsam freigegeben.
- **Rückfragen des Designers nur über den RE.** Zunächst als einfachere Variante vorgeschlagen. Der RE hat sich für den automatischen Bot-Dialog entschieden, mit Rundenbegrenzung gegen Endlosschleifen.

## Konsequenzen und betroffene Unterlagen

- Eingearbeitet in `requirement-factory.md`, `feature-vorgang.md`, `label-automatisierung.md`, `AGENTS.md`, die Skills `use-analyst` und `plan-work`, die Labelbeschreibungen und die Vorlage `templates/factory-projekt.md`.
- Technisch: Der Dispatcher kennt die Operationen `design` (Freigabe) und `consult` (Bot-Dialog), der GitHub-Workflow startet sie. Die Quellen erkennen ein menschlich gesetztes Label allgemein, nicht nur `RE-Eingang`.
- Der lokale `watch`-Betrieb startet den Designer bei einer Freigabe ebenfalls. Der Bot-Dialog läuft vorerst nur im GitHub-Actions-Weg, so wie die automatische Fortsetzung nach Antworten.
- Bewusst akzeptiert: Ein versehentlich gesetztes Label startet einen Designerlauf. Das Entfernen des Labels oder ein Kommentar stoppt ihn nicht; die Ergebnisse liegen aber nur in einem eigenen Branch und Draft-PR und werden nicht gemergt.
- UI-Design bleibt ein eigener ausdrücklicher Auftrag; die Freigabe beauftragt keinen UI-Designer (seit 27. Dezember 2026 geändert durch [DEC-021](DEC-021-ui-designer-startet-nach-annahme.md): Er startet nach der Annahme der Ausarbeitung, wenn sie ein UI verlangt). Der Integrator (`RE-QS`) bleibt ebenfalls ein eigener Schritt (seit 24. Dezember 2026 geändert durch [DEC-020](DEC-020-integrator-als-koordinator.md)).
- Bestehende unbestellte Entwürfe werden durch diese Regel weder nachträglich bestätigt noch gelöscht.

## Offene Punkte und spätere Nachträge

- Ein echter Durchlauf mit Freigabe, Rückfrage und Antwort steht noch aus. Lokale Tests belegen weder die Modellverarbeitung noch das Rückschreiben in den Tracker.
- Bot-Dialog für GitLab und Linear, sobald dort ein Ereignisempfänger läuft.
- Ob drei Rückfragerunden das richtige Maß sind, wird nach den ersten Läufen geprüft.

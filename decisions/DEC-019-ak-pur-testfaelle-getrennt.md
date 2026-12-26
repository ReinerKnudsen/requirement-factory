# DEC-019 Akzeptanzkriterien pur halten, Testfälle in eigenem Abschnitt führen

- Typ: methodisch.
- Status: angenommen.
- Geltungsbereich: Akzeptanzkriterien und Testfälle in PBIs nach diesem Playbook, einschließlich der Arbeit des Requirements Designers.
- Entscheidungsdatum: 22. Dezember 2026.
- Erfasst am: 22. Dezember 2026.
- Entscheidende Person beziehungsweise zuständige Rolle: RE.
- Quelle der Entscheidung: Rückmeldung des RE zum ersten PBI-Satz des Requirements Designers im ersten echten Ende-zu-Ende-Durchlauf.
- Verwandte Questions und betroffene Modelle, Anforderungen oder PBIs: PBI-Vorlage, Qualitätsprofil, Designer-Auftrag, Skills für Ausarbeitung, Grooming und Readiness.
- Vorgänger beziehungsweise Nachfolger: ändert [DEC-011](DEC-011-sollzustaende-und-testfaelle.md) in einem Punkt (Testfälle werden nicht mehr in den AK „mitgeliefert“); ergänzt [DEC-010](DEC-010-pbi-qualitaet-und-abhaengigkeiten.md).

## Kontext und Entscheidungsfrage

Bisher sollten Akzeptanzkriterien Beispiele, relevante Grenzfälle und möglichst fachliche Testfälle mitliefern (DEC-010, DEC-011). Im ersten PBI-Satz des Requirements Designers vermischten die Kriterien deshalb das erwartete Verhalten mit Beispielen, Gegenfällen und Abgrenzungen. Für den RE war dadurch schwer erkennbar, welches Verhalten nach der Umsetzung tatsächlich erwartet wird.

## Entscheidung

- Akzeptanzkriterien beschreiben ausschließlich das Verhalten, das nach Umsetzung des PBI erwartet wird: positiv, testbar und ohne technische Umsetzungsvorgaben.
- In den Akzeptanzkriterien stehen keine Beispiele, keine Testfälle und keine Abgrenzungen zu Dingen, die nicht (mehr) erwartet werden.
- Beispiele, relevante Grenzfälle und fachliche Testfälle stehen in einem eigenen PBI-Abschnitt „Testfälle“ direkt unter den Akzeptanzkriterien, jeweils mit Verweis auf das geprüfte Kriterium.
- Akzeptanzkriterien werden als allgemeine fachliche Regel ohne konkrete Beispieldaten formuliert. Aus ihnen allein muss die Funktion verständlich sein. Ein Gegeben–Wenn–Dann mit konkreten Daten (zum Beispiel bestimmte Namen oder Bestände) ist ein Testfall und gehört in den Abschnitt „Testfälle“.
- Abgrenzungen und Ausschlüsse stehen nur unter „Umfang und Ausschlüsse“.
- Reihenfolge der PBI-Vorlage: Ergebnis und Nutzen, Akzeptanzkriterien, Testfälle, Vorleistungen und Abhängigkeiten, Umfang und Ausschlüsse, Fachliche Grundlagen, Questions und Prüfansatz, Review und nächster Schritt.

Unverändert gelten aus DEC-011: positiver Sollzustand, Testbarkeit, möglichst mitgelieferte Testfälle (jetzt im eigenen Abschnitt) und die Unterscheidung zwischen entworfenen und durchgeführten Prüfungen.

## Begründung und betrachtete Alternativen

Der RE will an den Kriterien allein erkennen, was nach der Umsetzung gilt. Beispiele und Gegenfälle sind für die Prüfung wertvoll, verdecken in den Kriterien aber das eigentliche Verhalten. Abgrenzungen beschreiben, was nicht erwartet wird, und gehören damit zum Umfang. Am PBI-Satz zeigte sich zudem: Jedes Kriterium war ein Szenario mit konkreten Daten, die Regel dahinter musste der Leser selbst erschließen, und die fachliche Beschreibung der Funktion fehlte. Die bisherige Vorgabe „möglichst Given–When–Then“ hatte solche Szenarien begünstigt. Eine Alternativenabwägung wurde nicht angegeben und wird nicht erfunden.

## Konsequenzen und betroffene Unterlagen

Eingearbeitet in `templates/pbi.md`, `pbi-qualitaet.md`, `scripts/factory_dispatch.py` (Designer-Auftrag), die Skills `plan-work`, `groom-backlog` und `check-readiness`, `AGENTS.md`, `playbook.md` und `README.md` (Factory-PR 29). Fachprojekte erhalten die Regel mit einem Factory-Update. Bestehende PBIs bringt der Requirements Designer bei der nächsten Überarbeitung in diese Form.

## Offene Punkte und spätere Nachträge

### Nachtrag vom 23. Dezember 2026: Bulletliste zum Abhaken

Entscheidung des RE nach einem weiteren PBI-Satz: Die Akzeptanzkriterien jedes PBI stehen als kurze Bulletliste, ein kurzer Satz je Hauptpunkt, Einzelheiten und Folgen als Unterpunkte. Grund: Die Kriterien waren trotz Überarbeitung wortlastig; der RE will sie wie Checkpunkte abarbeiten statt Fließtext zu lesen. Das Format ist im [Qualitätsprofil](../pbi-qualitaet.md#form-bulletliste-zum-abhaken) beschrieben.

Ergänzung des Assistenten: Die stabile AK-ID steht in Klammern am Ende des Hauptpunkts, weil Testfälle und Anmerkungen darauf verweisen. Das Beispiel des RE enthielt keine IDs.

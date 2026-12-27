# DEC-021 UI-Designer startet nach der Annahme, wenn das Feature ein UI braucht

- Typ: methodisch.
- Status: angenommen.
- Geltungsbereich: Fachprojekte, die nach diesem Playbook mit Label-Automatisierung arbeiten.
- Entscheidungsdatum: 27. Dezember 2026.
- Erfasst am: 27. Dezember 2026.
- Entscheidende Person beziehungsweise zuständige Rolle: RE.
- Quelle der Entscheidung: Antwort des RE auf den Vorschlag „Designer schlägt vor, ich bestätige“, nach einem Probelauf der Rolle.
- Verwandte Questions und betroffene Modelle, Anforderungen oder PBIs: Rollentabelle, Feature-Vorgang, Label-Automatisierung, Issue 8 der Factory.
- Vorgänger beziehungsweise Nachfolger: ergänzt [DEC-018](DEC-018-freigabe-label-als-designauftrag.md) und ersetzt die Regel, dass der UI-Designer immer einen eigenen ausdrücklichen Auftrag braucht und nie aus einem Label startet.

## Kontext und Entscheidungsfrage

Der RE will, dass der UI-Designer nach der Annahme von PBIs und AK von selbst beginnt. Nicht jedes Feature hat aber eine Oberfläche. Zu klären war, wer entscheidet, ob ein UI gebraucht wird, und woran der Dispatcher es erkennt.

## Entscheidung

- Der Requirements Designer beurteilt jedes PBI mit der Frage: Muss eine Person in diesem Schritt im System etwas sehen, eingeben, auswählen oder auslösen?
- Er schreibt das Ergebnis in eine Zeile: `UI: nötig für …`, `UI: vorhanden, …` oder `UI: nicht nötig, weil …`.
- Der RE bestätigt die Zeile mit `RE-Ausarbeitung-bestaetigt`. Bei „nötig“ startet danach der UI-Designer.
- Ändert der angenommene UI-Entwurf AK, arbeitet der Requirements Designer sie ein, und der RE nimmt die Ausarbeitung erneut an.

## Begründung und betrachtete Alternativen

Der Requirements Designer kennt jedes PBI und kann den Bedarf begründen; der RE behält die Entscheidung, ohne einen weiteren Schritt zu tun. Verworfen wurden: ein eigenes Label des RE für jeden UI-Start (zusätzlicher Handgriff, leicht vergessen), der Start nach jeder Annahme (nutzlose Läufe bei Features ohne Bedienung) und die Entscheidung allein durch den Requirements Designer (der RE sähe sie nicht).

## Konsequenzen und betroffene Unterlagen

Ausgestaltung durch den Assistenten, änderbar ohne neue Entscheidung:

- Neue Phase `RE-UI-Design`, damit sichtbar ist, dass der UI-Designer arbeitet und wem ein Kommentar gilt. Angenommen wird der Entwurf mit dem vorhandenen Label `RE-Ausarbeitung-bestaetigt`.
- Der UI-Designer beginnt nach Konzeptabgleich und Junior-Prüfung. Öffnet eine davon das Feature wieder, wartet er bis zur nächsten Annahme.
- Folgen für AK stehen in `folgen.md` neben dem Entwurf, bis sie eingearbeitet sind.
- Ausarbeitungen ohne UI-Zeile starten nichts.

Eingearbeitet in `scripts/factory_ui.py`, `scripts/factory_dispatch.py`, `scripts/factory_ui_check.py`, `scripts/klaerung/`, `templates/github-re-analyst.yml`, `ui-designer.md`, `requirement-factory.md`, `feature-vorgang.md`, `label-automatisierung.md`, `klaerungs-ui.md`, `playbook.md` und `AGENTS.md`.

## Offene Punkte und spätere Nachträge

- Noch kein automatischer Lauf in einem echten Fachprojekt.

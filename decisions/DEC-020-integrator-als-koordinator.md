# DEC-020 Integrator koordiniert Änderungen zwischen Features

- Typ: methodisch.
- Status: angenommen.
- Geltungsbereich: Feature-übergreifende Prüfungen und Änderungen in Fachprojekten, die nach diesem Playbook arbeiten.
- Entscheidungsdatum: 24. Dezember 2026.
- Erfasst am: 24. Dezember 2026.
- Entscheidende Person beziehungsweise zuständige Rolle: RE.
- Quelle der Entscheidung: Rückmeldung des RE zum Entwurf eines Regelwerks für Änderungen an bestehenden Features.
- Verwandte Questions und betroffene Modelle, Anforderungen oder PBIs: Rollentabelle, Feature-Vorgang, Label-Automatisierung.
- Vorgänger beziehungsweise Nachfolger: ergänzt [DEC-018](DEC-018-freigabe-label-als-designauftrag.md); dort war der Integrator ein eigener, nicht automatischer Schritt.

## Kontext und Entscheidungsfrage

Ausarbeitungen verschiedener Features beeinflussen sich: Eine geänderte Rolle oder Regel in einem Feature kann eine angenommene Ausarbeitung in einem anderen überholen. Bisher blieb das liegen, bis ein Mensch es bemerkte. Zu klären war, wer solche Folgen verantwortet, wer sie einarbeitet und wodurch die Arbeit beginnt.

## Entscheidung

- Der Integrator ist ein Koordinator. Er erkennt Handlungsbedarf und delegiert Prüfungen und Korrekturen an den Analysten und den Requirements Designer. Nur diese beiden ändern Fachliches.
- Die Verantwortung für eine Änderung zwischen Features liegt durchgängig bei ihm.
- Er wird immer eingeschaltet, wenn Feature-übergreifend gearbeitet wurde, und regelmäßig, wenn mehrere Features fertig sind.
- Worker werden dabei ohne manuellen Eingriff des RE angesprochen und gestartet. Fachliche Fragen an den RE bleiben beim RE.

## Begründung und betrachtete Alternativen

Der RE will Verantwortung an einer Stelle und keine manuellen Anstöße. Eine zusätzliche schreibende Rolle würde die Zuständigkeit für Konzept (Analyst) und PBIs (Requirements Designer) verwischen. Der erste Entwurf sah den Integrator als Prüfstelle vor jeder Annahme; der RE hat ihn durch die beiden Auslöser ersetzt.

## Konsequenzen und betroffene Unterlagen

Ausgestaltung durch den Assistenten, änderbar ohne neue Entscheidung:

- „Mehrere fertige Features“ heißt drei angenommene Features, die der Integrator noch nicht betrachtet hat (`REGULAR_AFTER` in `scripts/factory_integrator.py`).
- Übergreifende Arbeit melden Analyst und Requirements Designer mit der Zeile `Betrifft auch: #<Nummer>`. Sie zählt, sobald der RE den Umfang freigegeben hat.
- Ein Hinweis auf ein angenommenes Feature öffnet dessen Ausarbeitung wieder; der RE nimmt sie erneut an.
- Nach drei Runden ohne menschlichen Beitrag endet die Kette; in der letzten Runde beauftragt der Integrator den Analysten, den RE entscheiden zu lassen.
- Der Integrator setzt keine Phase. `RE-QS` wird vom automatischen Ablauf nicht verwendet, bleibt aber gültig.

Eingearbeitet in `scripts/factory_integrator.py`, `scripts/factory_dialog.py`, `scripts/factory_dispatch.py`, `templates/github-re-analyst.yml`, `requirement-factory.md`, `feature-vorgang.md`, `label-automatisierung.md`, `playbook.md`, `branch-und-merge-regeln.md` und `AGENTS.md`.

## Offene Punkte und spätere Nachträge

- Noch kein Lauf in einem echten Fachprojekt; die Zahl drei und die Auswahl der verglichenen Features sind dort zu erproben.
- Automatisch startet der Integrator nur über GitHub Actions. Für GitLab fehlt der Auslöser, die Logik (`integrate`) ist unabhängig davon.

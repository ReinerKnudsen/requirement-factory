# UI-Designer: vom angenommenen Feature zur bedienbaren Oberfläche

Der **Requirements Designer** beschreibt in PBIs und Akzeptanzkriterien (AK), was das System tut. Der **UI-Designer** gestaltet, wie eine Person damit arbeitet: Ablauf, Ansichten, Eingaben, Meldungen. Er entwirft den ganzen Ablauf; ein PBI ist keine Bildschirmgrenze.

## Wann er startet

Der Requirements Designer schlägt vor, ob ein Feature ein UI braucht, der RE bestätigt es mit der Annahme ([DEC-021](decisions/DEC-021-ui-designer-startet-nach-annahme.md)). Die Prüffrage je PBI lautet: **Muss eine Person in diesem Schritt im System etwas sehen, eingeben, auswählen oder auslösen?**

Das Ergebnis steht als eine Zeile im Abschnitt „## UI“ der PBI-Übersicht und im Abschlusskommentar:

| Zeile | Folge nach `RE-Ausarbeitung-bestaetigt` |
| --- | --- |
| `UI: nötig für PBI-2-01 und -02, weil eine Person dort Retouren annimmt.` | Der UI-Designer beginnt. Gibt es schon einen Entwurf, passt er ihn an. |
| `UI: vorhanden, der angenommene Entwurf passt weiterhin.` | Nichts startet. |
| `UI: nicht nötig, weil das System die Frist allein prüft.` | Nichts startet. |

Sieht der RE es anders, schreibt er das vor der Annahme als Kommentar. Fehlt die Zeile, etwa in älteren Ausarbeitungen, startet nichts. Ohne [Label-Automatisierung](label-automatisierung.md#ui-designer-nach-der-annahme) beauftragt der RE den UI-Designer in einer Session; dafür gibt es eine [Formulierungshilfe](templates/ui-design-auftrag.md).

## Zwei Stufen

1. **Ablauf und Skizzen.** Wie kommt die Person vom Anlass zum Ergebnis, mit Abbruch und Rückweg? Je Ansicht eine einfache Skizze mit Inhalt, Anordnung und Hauptaktion. Farben und Feinheiten fehlen bewusst.
2. **Prototyp.** Erst wenn der RE den Ablauf bestätigt hat: klickbar, mit allen Zuständen.

Ändert sich nur etwas an einem vorhandenen Prototyp, entfällt Stufe 1, solange Ansichten und Reihenfolge gleich bleiben.

| Der RE tut dies | In Stufe 1 | In Stufe 2 |
| --- | --- | --- |
| Er kommentiert oder merkt etwas an einer Komponente an. | Die Skizzen werden überarbeitet. | Der Prototyp wird überarbeitet. |
| Er setzt `RE-Ausarbeitung-bestaetigt`. | Der Prototyp entsteht („Ablauf passt“ als Kommentar genügt auch). | Der Entwurf wird festgeschrieben. |

Jede Rückmeldung wird sofort bearbeitet, ohne weitere Bestätigung. Der UI-Designer prüft sie kritisch: Er setzt sie um, beantwortet sie oder widerspricht mit Grund.

## Was er liefert

Alles liegt im Fachprojekt unter `ui-design/entwuerfe/feature-<Nummer>/`:

| Datei | Inhalt |
| --- | --- |
| `README.md` | Stufe, zugrunde liegende PBIs, je AK die Stelle im Entwurf (oder warum es keine sichtbare gibt), was geprüft wurde |
| `ablauf.html` | Stufe 1 |
| `prototyp.html` | Stufe 2 |
| `folgen.md` | Nur wenn der Entwurf PBIs oder AK ändert oder dort etwas fehlt: je Punkt das AK und ein Satz mit dem neuen Verhalten |

- Jede HTML-Datei läuft ohne Netz und ohne Installation, mit erfundenen Beispieldaten.
- Jede Komponente, zu der man etwas sagen kann, trägt einen sprechenden Namen in `data-ui`. Daran hängen die Anmerkungen aus der [Klärungs-UI](klaerungs-ui.md#ui-entwurf-ansehen-und-anmerken).
- Zustände wie „leer“, „Fehler“ oder „gespeichert“ lassen sich über den Anker öffnen, zum Beispiel `prototyp.html#fehler`.

`ui-design/gestaltung.md` hält kurz fest, was für alle Features gilt: Zielgeräte, Stil und wiederkehrende Muster. Fehlt die Datei, schlägt der UI-Designer sie im ersten Lauf vor. Vorlagen des RE liegen in `ui-design/vorlagen/`; der UI-Designer liest sie selbst und verändert sie nie. Ist nicht erkennbar, ob eine Vorlage verbindlich ist, fragt er.

## Was einen guten Entwurf ausmacht

Diese Muster stammen aus Rückmeldungen des RE im Probelauf (Dezember 2026). `ui-design/gestaltung.md` des Fachprojekts geht vor.

- **Vertraut vor originell.** Bekannte Bedienmuster und Standardelemente des Browsers. Gleiche Arten von Feldern sehen gleich aus.
- **Schlank.** Nur was zur Aufgabe beiträgt. Keine Hinweise auf Kürzel, keine Seitenleiste, die Offenes noch einmal auflistet.
- **Überblick.** Zusammengehörige Eingaben stehen auf einer Seite statt in Einzelschritten. Speichern und Abbrechen schließen das Formular unten ab.
- **Speichern ist nie gesperrt.** Ein Klick mit fehlenden oder falschen Angaben speichert nichts und zeigt alle betroffenen Felder.
- **Fehler verhindern.** Felder mit fester Länge oder festem Zeichenvorrat nehmen nichts anderes an. Übliche Kurzformen beim Tippen werden verstanden, etwa ein Datum ohne Punkte.
- **Fehler erklären.** Falsches wird beim Verlassen des Feldes gemeldet, Fehlendes erst beim Speichern. Die Meldung steht am Feld und ist ein vollständiger Satz: „Die Bestellnummer muss angegeben werden.“ statt „Fehlt noch“.
- **Nichts geht verloren.** Eingaben bleiben bei Fehlern erhalten; Folgenschweres wird vorher bestätigt.
- **Sprache des Fachmodells.** Dasselbe heißt überall gleich. Freiwillige Angaben heißen „optional“.
- **Für alle bedienbar.** Jedes aktive Element ist mit der Tabulatortaste erreichbar, der Fokus sichtbar, jedes Feld dauerhaft beschriftet, Bedeutung nie nur eine Farbe. Zielwert: [WCAG 2.2](https://www.w3.org/TR/WCAG22/) AA.

## Prüfen vor dem Vorlegen

1. `scripts/factory_ui_check.py <Datei>` ausführen und die Bilder ansehen: Zielbreiten, alle Zustände, keine Skriptfehler.
2. Den Ablauf mit `--test` durchspielen: einmal bis zum Ergebnis, einmal mit fehlenden Angaben, einmal mit Abbruch.
3. Jedes AK an der Stelle aufsuchen, die in der README steht.

Gibt es keinen Browser, sagt der UI-Designer das. „Geprüft“ heißt ausgeführt. Der Klick des RE ersetzt nichts davon, und nichts davon ersetzt ihn.

## Wer worüber entscheidet

| Frage | Zuständig |
| --- | --- |
| Gestaltung innerhalb der AK | UI-Designer |
| Der Entwurf ändert ein AK oder braucht eine fehlende Regel | UI-Designer schreibt es in `folgen.md` und in seinen Kommentar. Mit der Annahme bestätigt der RE es, der Requirements Designer arbeitet es ein, und der RE nimmt die Ausarbeitung noch einmal an. |
| Das Feature soll mehr oder etwas anderes können | Der RE entscheidet. Der UI-Designer nennt es unter „Zu klären“ und entwirft es nicht mit. |
| Ein anderes Feature ist betroffen | UI-Designer meldet es mit `Betrifft auch: #<Nummer>`; der Integrator übernimmt. |

Der UI-Designer ändert keine PBIs, AK, Konzepte oder Fachmodelle und schreibt keinen Produktcode. Ein angenommener Entwurf ist kein Auftrag zur Umsetzung. Der Junior Engineer bekommt den Entwurf nicht zu sehen.

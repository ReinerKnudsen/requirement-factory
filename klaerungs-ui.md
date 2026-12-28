# Klärungs-UI

Eine lokale Webseite, auf der der RE die Fragen und Annahmen des Assistenten beantwortet, ohne im Issue zu scrollen. Sie ist eine reine Kommunikationsschicht: Alle Inhalte bleiben in GitHub oder GitLab, dort landen auch die Antworten.

Entscheidungen des RE vom 23. Dezember 2026: Die UI kommt aus der Factory statt aus dem Fachprojekt, läuft auf localhost und braucht keine Installation (nur Python und einen aktuellen Browser).

## Starten

Im Terminal in den Ordner des Fachprojekts wechseln und das Skript aus dem Factory-Checkout aufrufen:

```sh
python3 /pfad/zur/factory/scripts/factory_klaerung.py
```

Der Browser öffnet sich mit `http://127.0.0.1:8770`. Beenden mit Strg+C. Welche Quelle gemeint ist, liest die UI aus `factory-source.json`. Weitere Schalter: `--project-root` (statt des aktuellen Ordners), `--port`, `--no-browser`. Zwei Fachprojekte gleichzeitig brauchen zwei Ports.

Das Fachprojekt muss dafür nicht aktualisiert werden; es genügt ein Factory-Checkout, der die UI enthält.

## Einmalig: persönlicher Zugang

Beim ersten Start führt die Seite durch die Einrichtung. Es gibt danach zwei getrennte Zugänge:

| Datei im Fachprojekt | Wer | Wofür |
| --- | --- | --- |
| `.env.analyst` | Bot | Fragen, Entwurf und Labels des Assistenten |
| `.env.re` | du | deine Antworten aus der Klärungs-UI |

Die Trennung ist nötig, weil der Assistent nur auf Beiträge von Menschen reagiert. Eine Antwort unter dem Namen des Bots würde keine neue Runde starten. Die UI lehnt den Bot-Token deshalb ab.

- **GitHub:** Fine-grained Token deines Kontos, nur dieses Repository, Berechtigung Issues: Read and write. Verlangt die Organisation eine Freigabe, funktioniert der Token erst danach.
- **GitLab:** persönlicher Token mit Scope `api`. Einen engeren Scope zum Schreiben von Kommentaren nutzt die UI nicht.
- **Linear:** wird noch nicht unterstützt.

`.env.re` bleibt auf dem Rechner. Die UI trägt die Datei in `.git/info/exclude` ein, sodass Git sie ignoriert, und begrenzt die Dateirechte. Läuft der Token ab, zeigt die Seite die Einrichtung von selbst wieder an. Für ein anderes Konto die Datei löschen und die UI neu starten.

## Aufbau

- **Tabs:** jedes offene Issue mit RE-Label. Die gelbe Zahl nennt die offenen Punkte. Features mit `RE-Ausarbeitung-bestaetigt` sind ausgeblendet; „Abgeschlossene zeigen“ blendet sie ein. Die Wahl bleibt im Browser gespeichert.
- **Links oben:** die aktuelle Runde und alles, was aus früheren Runden noch offen ist. Ältere Beiträge sind eingeklappt, ebenso die Arbeit der Assistenten untereinander (siehe [unten](#was-eingeklappt-ist)).
- **Links unten:** das Antwortfeld mit allen offenen Kennungen. Ein Klick auf eine Kennung springt an ihre Zeile; steht der Cursor in einer Zeile, zeigt der obere Bereich die Frage dazu. Die Trennlinie lässt sich verschieben.
- **Rechts, Tab „Konzept“:** Anliegen, aktueller Entwurf des Analysten und am Ende alle Annahmen mit Status.
- **Rechts, Tab „PBIs“:** die PBIs zum Aufklappen, danach die übrigen Dateien der Ablage. In einem PBI sind „Ergebnis und Nutzen“ und „Akzeptanzkriterien“ offen, alle anderen Abschnitte öffnest du bei Bedarf (Entscheidung RE, 27. Dezember 2026). Die rechte Seite ist einklappbar.
- **Rechts, Tab „UI-Entwurf“:** Ablauf, Skizzen und Prototyp des UI-Designers zum Ausprobieren, sobald es einen Entwurf gibt.
- **Rechts, Tab „Offen“:** alles Offene, getrennt nach „Wartet auf deine Antwort“, „Musst du noch klären“ und „Erledigen die Assistenten“.

Gelb bedeutet überall: noch ohne Antwort.

Die PBIs liest die UI über Git aus `pbis/feature-<Nummer>/`, ohne die Arbeitskopie zu ändern: während der Ausarbeitung aus dem neuesten Branch `<engine>/re-design-<Nummer>-…`, nach `RE-Ausarbeitung-bestaetigt` aus dem Hauptbranch. Der persönliche Token braucht dafür kein weiteres Recht, aber `git fetch` muss im Ordner des Fachprojekts ohne Passwortabfrage funktionieren. Gelingt es nicht, zeigt die UI den letzten bekannten Stand und sagt das. Eine abweichende PBI-Ablage aus `factory.md` kennt sie noch nicht.

## Verbrauch

Unter dem Titel eines Features steht, wie viele Läufe es bisher gebraucht hat, mit Tokens und geschätzten Kosten. Was darin zählt, steht in [label-automatisierung.md](label-automatisierung.md#verbrauch-je-lauf).

## UI-Entwurf ansehen und anmerken

Der Tab zeigt den Entwurf so, wie ihn der UI-Designer gebaut hat; du kannst ihn direkt bedienen. „Breit ansehen“ gibt ihm die ganze Fensterbreite.

„Anmerken“ schaltet um: Der nächste Klick bedient den Entwurf nicht, sondern wählt eine Komponente aus. Deine Anmerkung landet wie eine Anmerkung zum Konzept beim Antwortfeld und geht mit „Antwort senden“ raus, mit Komponente und Fassung. Mehrere Anmerkungen gehen zusammen als ein Kommentar.

Der Entwurf läuft abgeschottet: Er kann nichts nachladen, die Klärungs-UI nicht bedienen und nichts im Browser speichern. Gelesen wird er wie die PBIs über Git aus `ui-design/entwuerfe/feature-<Nummer>/`, während der Arbeit aus `<engine>/re-ui-<Nummer>-…`, danach aus dem Hauptbranch.

## Offene Punkte

Der Tab „Offen“ (Vorgabe RE, 27. Dezember 2026) speichert nichts, er wird bei jedem Laden neu gebildet. Beantwortetes und Erledigtes verschwindet deshalb von selbst:

- Offene Fragen und Annahmen kommen aus dem Dialog.
- Alles andere kommt aus dem Abschnitt „## Offen“ in der README der PBI-Ablage, den der Requirements Designer fortschreibt. Punkte mit `RE:` musst du klären, Punkte mit `Factory:` erledigt ein Assistent. Ältere Ausarbeitungen kennen diese Zuordnung noch nicht; ihre Punkte stehen unter „Noch nicht zugeordnet“.

Die Zahl am Tab zählt nur, was dich betrifft oder noch nicht zugeordnet ist.

## Kennungen nachschlagen

Kennungen wie `R-07`, `DEP-12` oder `AK-12-01-03` sind gepunktet unterstrichen. Ein Klick zeigt, was dahintersteht und aus welcher Datei es stammt; Kennungen darin lassen sich ebenso öffnen. „Im Zusammenhang zeigen“ springt zur Stelle in den PBIs.

Gesucht wird in den PBIs aller Features, auch in noch nicht angenommenen, und in den Fachmodellen. Gibt es mehrere Fassungen, gilt die, mit der das geöffnete Feature arbeitet. Eine Kennung ohne Unterstreichung ist dort nirgends festgelegt.

## Was eingeklappt ist

Offen sichtbar bleiben der neueste Bericht und alles, worauf noch eine Antwort fehlt. Eingeklappt sind:

- Rückfragen, Hinweise und Prüfvermerke, die sich die Assistenten gegenseitig schreiben, und der Bericht des Junior Engineers,
- ein Bericht, den ein neuerer nach solchen Beiträgen ersetzt hat,
- der Teil eines Berichts unter der Zeile „Für die Assistenten“.

Diese Zeile und die kürzeren Berichte setzen im Fachprojekt einen Factory-Stand ab dem 27. Dezember 2026 voraus. Alles andere gilt sofort, auch für bestehende Features.

## Stellen anmerken

Rechts eine Stelle markieren, „Anmerken“ wählen und die Anmerkung schreiben. Mehrere Anmerkungen sammeln sich über dem Antwortfeld und gehen mit „Antwort senden“ zusammen mit den Antworten als ein Kommentar ins Issue:

```text
Anmerkung zu PBI-12-01, AK-12-01-03:
> „Die Rückgabe ist binnen 14 Tagen möglich.“

Ab wann zählt die Frist?
```

Wer sie bearbeitet, bestimmt die Phase: in `RE-Analyse` und `RE-Umfang-zur-Sichtung` der Analyst, in `RE-Design` der Requirements Designer, auch bei Anmerkungen zum Konzept. In anderen Phasen reagiert niemand, deshalb bietet die UI dort kein Anmerken an. In `RE-Analyse` startet eine Anmerkung auch ohne Fragen-ID eine Runde; das setzt einen Factory-Stand im Fachprojekt voraus, der Anmerkungen kennt.

Bis zum Senden liegen Anmerkungen nur im Browser. Danach steht im Issue das Zitat; die Hervorhebung verschwindet.

## Übergreifend fragen

Der Tab „Übergreifend“ beantwortet Fragen über alle offenen Features hinweg, etwa nach Widersprüchen zwischen zwei Entwürfen, ohne dass ein Branch gemergt wird (Entscheidung RE, 23. Dezember 2026). Es antwortet die `engine` aus `factory-source.json`, also Claude Code, Codex oder Mistral Vibe, auf dem eigenen Rechner und mit dem eigenen Login. Sie muss dort installiert und angemeldet sein: im Terminal einmal `claude`, `codex login` beziehungsweise `vibe --setup` ausführen. Die Fragen zählen auf dieses Konto, und die Texte gehen dafür an dessen Anbieter.

Vor jeder Frage stellt die UI den aktuellen Stand in einem temporären Ordner zusammen: Anliegen, Konzept und Dialog aller offenen Issues, die PBIs, die angenommenen Fachmodelle und die Modellentwürfe aus den Branches des Analysten. Jede Datei nennt ihren Stand, zum Beispiel „Entwurf“ oder „angenommen“.

- **Fundstellen** in der Antwort sind Links. Ein Klick zeigt Konzept oder PBI rechts, das Gespräch bleibt links stehen. Eine Fundstelle im Dialog öffnet das Feature selbst.
- **Vorschläge** für eine Änderung lassen sich mit „Als Anmerkung übernehmen“ in das betroffene Feature legen. Dort prüft und sendet sie der RE wie jede andere Anmerkung.
- **Was der Chat nicht tut:** ins Issue schreiben, Labels setzen, Runden starten oder Dateien ändern. Tokens bekommt er nicht.

Claude Code und Mistral Vibe können in diesem Ordner nur lesen und suchen und haben kein Werkzeug fürs Internet. Codex kennt diese Einschränkung so nicht: Seine Sandbox verhindert Änderungen, es liest aber mit Befehlen und kann dabei auch Dateien außerhalb des Ordners lesen.

Das Gespräch liegt nur im Arbeitsspeicher der UI und ist nach ihrem Beenden weg. Was bleiben soll, gehört als Anmerkung oder Antwort ins Issue.

## Antworten

Das Feld enthält normalen Text. Jede Antwort beginnt mit ihrer Kennung, Annahmen stehen unter ihrer Frage:

```text
F1.1: An der Bestellnummer.
AN-01: bestätigt
AN-02: geändert: Eindeutig je Kalenderjahr.
```

Sind alle Annahmen zu einer Frage bestätigt, geändert oder begründet abgelehnt, gilt auch die Frage als beantwortet (Entscheidung RE, 24. Dezember 2026). Ein Text hinter der Fragen-ID ist dann eine zusätzliche Information. Beides darf auch in einer Zeile stehen: `F1.1: AN-01: bestätigt`.

Alle Antworten gehen als ein Kommentar raus, damit der Assistent nur einmal startet. Leere Kennungen werden weggelassen; vor dem Senden nennt die UI, was noch fehlt. Ein angefangener Text bleibt im Browser erhalten, auch nach einem Neustart. Kam inzwischen ein neuer Beitrag, wird nichts gesendet, sondern erst der neue Beitrag gezeigt.

Mit GitHub Actions beginnt nach dem Senden die nächste Runde. Mit dem lokalen Starter (`watch`) beginnt sie, sobald er auf dem Rechner der zugewiesenen Person läuft und frei ist, siehe [Label-Automatisierung](label-automatisierung.md).

## Labels setzen

Die UI bietet immer nur den nächsten Schritt an, der dem RE zusteht (Entscheidung RE, 23. Dezember 2026). Alle anderen Wechsel nehmen Analyst, Requirements Designer, UI-Designer und Dispatcher vor.

| Aktuelles Label | Schaltfläche | Gesetztes Label | Folge |
| --- | --- | --- | --- |
| keines | Feature starten | `RE-Eingang` | Der Analyst beginnt. |
| `RE-Analyse` oder `RE-Umfang-zur-Sichtung` | Umfang bestätigen | `RE-Umfang-bestaetigt` | Der Requirements Designer beginnt. |
| `RE-Design` | Ausarbeitung annehmen | `RE-Ausarbeitung-bestaetigt` | Die Ausarbeitung wird gemergt, der Analyst gleicht das Konzept an. Braucht das Feature ein UI, beginnt danach der UI-Designer; der Dialog nennt vor dem Setzen, ob es so ist. |
| `RE-UI-Design`, nur Ablauf und Skizzen | Ablauf bestätigen | `RE-Ausarbeitung-bestaetigt` | Der UI-Designer baut den Prototyp. |
| `RE-UI-Design`, Prototyp liegt vor | UI-Entwurf annehmen | `RE-Ausarbeitung-bestaetigt` | Der Entwurf wird festgeschrieben; Folgen für AK arbeitet der Requirements Designer ein. |
| alle anderen | keine | | Hier ist der RE nicht am Zug. |

Solange Fragen oder Annahmen offen sind, lässt sich der Umfang nicht bestätigen: Eine Freigabe soll nichts stillschweigend mitbestätigen (Entscheidung RE, 23. Dezember 2026). Außerdem nennt die UI vor dem Setzen die Folge und weist auf nicht gesendeten Text und eine noch laufende Antwort hin. Hat sich das Feature seit dem letzten Laden geändert, wird das Label nicht gesetzt und erst der neue Stand gezeigt.

Die Folgen treten mit GitHub Actions sofort ein. Der lokale Starter (`watch`) führt dieselben Schritte aus, sobald er läuft und frei ist.

In `RE-Umfang-zur-Sichtung` ist nichts mehr offen. Ein Kommentar gilt dort als Änderungswunsch und holt das Feature zurück in `RE-Analyse`. Das setzt den Workflow ab dem 23. Dezember 2026 voraus; bei einem älteren weist die UI darauf hin, dass nichts startet.

## Woher der Status einer Annahme kommt

Die UI speichert keinen Status, sie liest ihn aus dem Dialog und dem Entwurf:

| Status | Bedeutung |
| --- | --- |
| offen | noch keine Antwort, oder in einer neuen Frage erneut gestellt |
| bestätigt | „bestätigt“ in der Antwort oder im Entwurf als bestätigt geführt |
| abgelehnt | „abgelehnt“, „nicht bestätigt“ oder „falsch“ in der Antwort |
| geändert | die Antwort beginnt mit „geändert“ |
| beantwortet | frei formulierte Antwort, die keinem der Fälle eindeutig entspricht |
| mit Freigabe übernommen | bis zur Freigabe unbeantwortet geblieben |

Es zählt der erste Satz zur jeweiligen Kennung. Nennt ein Beitrag eine Annahme nur nebenbei, etwa als Quelle aus einem anderen Feature oder mit „war bereits bestätigt“, gilt sie nicht als offen. Beginnt eine Frage mit „(ersetzt F5.1)“, ist die ältere Frage erledigt. Maßgeblich bleibt, was im Issue steht.

## Grenzen

- Zurück geht es nur in GitHub oder GitLab, etwa von `RE-Design` zu `RE-Analyse` oder für einen Neustart mit `RE-Eingang`. Trägt ein Issue mehrere RE-Labels, muss es dort bereinigt werden.
- Der Bot heißt bei GitHub technisch „User“ wie ein Mensch. Die UI erkennt ihn daran, dass er eine Fragen-ID als Erster nennt. Erfindet ein anderer RE selbst eine neue Fragen-ID, wird er fälschlich als Assistent angezeigt.
- Die Seite nimmt nur Anfragen vom eigenen Rechner an und ist nicht für den Betrieb auf einem Server gedacht.

## Aufbau des Codes

| Datei | Aufgabe |
| --- | --- |
| `scripts/factory_klaerung.py` | Startbefehl |
| `scripts/klaerung/dialog.py` | liest Fragen, Annahmen und Status aus den Beiträgen |
| `scripts/klaerung/access.py` | Token, Lesen und Schreiben über die Connectoren aus `factory_source` |
| `scripts/klaerung/pbis.py` | liest PBIs und Fachmodelle über Git |
| `scripts/klaerung/entries.py` | findet, was eine Kennung bedeutet |
| `scripts/klaerung/chat.py` | übergreifender Chat: Unterlagen, Start der Engine, Gespräch |
| `scripts/klaerung/phases.py` | erlaubte Labelschritte des RE |
| `scripts/klaerung/server.py` | lokale HTTP-Schnittstelle |
| `scripts/klaerung/ui/answer.js` | Regeln des Antwortfelds, reiner Text ohne Browser |
| `scripts/klaerung/ui/notes.js` | Anmerkungen: Fundstelle, Zitat, Wiederfinden der Stelle |
| `scripts/klaerung/ui/open.js` | offene Punkte und der Teil „Für die Assistenten“ |
| `scripts/klaerung/ui/chat.js` | übergreifender Chat: Anzeige, Fundstellen, Vorschläge |
| `scripts/klaerung/ui/phases.js` | Texte und Hinweise zu den Labelschritten |
| `scripts/klaerung/ui/text.js`, `app.js`, `style.css` | Darstellung |

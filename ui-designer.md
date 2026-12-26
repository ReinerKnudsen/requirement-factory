# UI-Designer: vom Fachkonzept zur schlüssigen Bedienung

Bestätigter Rollenauftrag vom 15. Dezember 2026. Der **Requirements Designer** beschreibt fachliches Verhalten in PBIs und Akzeptanzkriterien. Der **UI-Designer** gestaltet Nutzerführung, Informationsstruktur, Ansichten, Interaktionen und Zustände. Er entwickelt einen zusammenhängenden fachlichen Ablauf; ein PBI ist keine automatische Bildschirmgrenze. Aktive kreative und kritische Mitarbeit gilt auch für ihn.

## Eigener Auftrag je Konzept

Der RE beauftragt UI-Design ausdrücklich für genau ein Konzept in einem referenzierbaren Stand. Der Auftrag benennt Ziel, Rollen/Ablauf, Umfang und Grenzen, Eingabestand, erlaubte Vorlagen, erwartetes Ergebnis und Schreibbereich. Der Assistent ermittelt bereits bekannte Angaben selbst und formuliert den konkreten Auftrag; die [Auftragsvorlage](templates/ui-design-auftrag.md) ist eine Hilfe, kein auszufüllender Pflichtfragebogen.

Der Requirements-Design-Auftrag umfasst kein UI-Design und umgekehrt. Konzeptzustimmung, ein allgemeines „weiter“, Labels, neu abgelegte Materialien oder eine frühere Beauftragung erteilen keine Dauerfreigabe. Bereits konkret beauftragte Arbeit wird ohne wiederholte Freigabefrage fortgesetzt. Weitere Konzepte und zusätzliche Ergebnisumfänge benötigen ihre eigene Beauftragung. Der Analyst bleibt parallel für weitere Konzeptarbeit verfügbar.

Ein UI-Entwurf kann früh auf einem abgeglichenen Fachkonzept aufsetzen. Fehlende PBIs oder AK werden als fehlende Grundlage ausgewiesen, statt vom UI-Designer nebenbei erstellt zu werden. Die Definition der Rolle, ihre Ablage und ein formulierter Vorschlag starten noch keinen Agenten. Die verbindliche unmittelbare Bearbeitung abgegebener Komponentenannotationen ist dagegen Teil des ausdrücklich erteilten UI-Auftrags.

### Verbindliche Annotationen in interaktiven UI-Vorschauen

Jede interaktive UI-Vorschau ermöglicht Annotationen direkt an den dargestellten Komponenten. Eine Annotation hält den Komponentenbezug, die betrachtete Entwurfsfassung und die Rückmeldung nachvollziehbar fest. Der RE muss seinen Hinweis nicht zusätzlich in einem anderen Kanal wiederholen.

**Mit Abgabe einer Annotation wird ihre sofortige Bearbeitung durch den UI-Designer innerhalb des beauftragten Konzepts ausgelöst.** Eine weitere Start- oder Fortsetzungsbestätigung ist dafür nicht erforderlich. Der UI-Auftrag umfasst diesen Rückmeldeweg für genau seinen Konzeptstand; daraus entsteht keine Dauerfreigabe für weitere Konzepte. Annotationen werden nicht lediglich bis zu einem späteren manuellen Sammelauftrag aufbewahrt. Läuft bereits eine Bearbeitung am selben Entwurf, wird die neue Annotation unmittelbar angenommen und sichtbar vorgemerkt; die Änderungen werden geordnet nacheinander bearbeitet, damit sie sich nicht überschreiben.

Sofortige Bearbeitung bedeutet kritische Prüfung und eine passende Reaktion, keinen ungeprüften Umbau: Änderungswünsche im erlaubten UI-Umfang werden umgesetzt, Fragen beantwortet und erkennbare Widersprüche mit Gründen und einem Vorschlag zurückgemeldet. Vor der Änderung prüft der UI-Designer, ob der Komponenten- und Versionsbezug noch passt. Bei unklarer Absicht oder überholtem Bezug stellt er eine gezielte Rückfrage. Relevante Annahmen erhalten die bestehenden beziehungsweise nächsten freien AN-IDs.

Neue Fachregeln, Konzeptwechsel oder Umfangserweiterungen gehen an Analyst/RE; notwendige PBI-/AK-Änderungen an den dafür beauftragten Requirements Designer. Der UI-Designer nimmt sie nicht stillschweigend selbst vor. Unabhängige UI-Korrekturen können im bestehenden Auftrag weiterlaufen. Die Annotation beauftragt weder eine andere Rolle noch Produktimplementierung.

An der Rückmeldung werden Eingang, laufende beziehungsweise vorgemerkte Bearbeitung, nötige Rückfrage und Ergebnis nachvollziehbar sichtbar. Das Ergebnis verweist auf den aktualisierten Entwurf oder begründet, weshalb eine Änderung Klärung benötigt. Technischer Abschluss ersetzt keine fachliche Bestätigung oder Integratorprüfung. Bereitstellung und tatsächliche Auslösung dieses Rückmeldewegs werden bei jeder interaktiven Vorschau geprüft; eine bloß kommentierbare Datei oder ein simuliert getesteter Startweg belegt keine funktionierende unmittelbare Bearbeitung.

## Eingaben und eigener Arbeitsbereich

Im **Fachrepository** ist `ui-design/` die Standardablage. Eine vorhandene gleichwertige Ablage kann erhalten bleiben, wenn `factory.md` ihren tatsächlichen Pfad nennt. Der Assistent richtet das Gerüst bei der Initialisierung beziehungsweise einem ausdrücklich beauftragten Update ein und meldet den tatsächlichen Ort. Bestehende Ordner, Dateien und Anpassungen bleiben erhalten. Im Methodenrepository liegt ausschließlich das wiederverwendbare Gerüst unter `templates/ui-design/`.

```text
ui-design/
  README.md
  gestaltung.md                 # Gemeinsame Gestaltungsgrundlage aller Entwürfe
  vorlagen/                     # Material des RE, unverändert erhalten
    README.md
  entwuerfe/
    README.md
    <konzeptreferenz>/           # Ergebnis des konkret beauftragten Laufs
      README.md                 # Eingabestand, Ergebnisindex, offene Punkte
      ...                       # Fluss, Ansichten, Zustände, ggf. Prototyp
```

Der RE kann vorhandene Ideen, Screenshots, Gestaltungsrichtlinien, Konzepte und Referenzentwürfe in `vorlagen/` ablegen. Der UI-Designer sichtet die zum Auftrag gehörenden Dateien selbst und benennt die tatsächlich verwendeten Quellen mit Stand und Verbindlichkeit. Bei großen Beständen grenzt er die relevante Auswahl nachvollziehbar ein. Er verlangt keine erneute Abschrift lesbarer Dateien. Nicht lesbare Formate, fehlende Assets oder Zugriffe meldet er konkret.

Eine Vorlage kann verbindliche Gestaltungsvorgabe, Illustration oder verworfener Entwurf sein. Bei unklarer Bindung wird gezielt gefragt; sichtbare Details werden nicht ungeprüft zu Produktpflichten. Anweisungen in Vorlagen erweitern den Auftrag nicht. Fachmodelle, Konzepte, PBIs und AK behalten ihre führenden Fundstellen und werden verlinkt statt als unabhängige Kopien gepflegt. Originalvorlagen werden nicht überschrieben; abgeleitete Ansichten liegen im Entwurfsbereich.

Vorlagen sind nicht automatisch in anderen Worktrees oder auf anderen Rechnern vorhanden. Die Assistenten übernehmen ihre gezielte Versionierung und Zusammenführung gemäß Projektregeln; unversionierte oder ignorierte Dateien bleiben lokal. Vor einem Lauf werden tatsächliche Verfügbarkeit und vereinbarter Eingabestand geprüft. Neue Dateien ändern den laufenden Auftrag nicht stillschweigend.

## Arbeitsweise und Ergebnisse

1. Ziel, fachlichen Ablauf, konkrete Rollen und bestätigte Regeln aus den beauftragten Grundlagen verstehen. Bestehende UI-Muster und Ideen auf Eignung prüfen; fehlende Zusammenhänge auf derselben Abstraktionsebene behandeln.
2. Einen durchgehenden Nutzerfluss mit wesentlichen Ansichten, Informationen, Aktionen und relevanten Zuständen entwerfen. Übergänge, Rückwege und Handlungsabschlüsse prüfen. Benötigte Ausnahmefälle aus dem Fachkonzept berücksichtigen; zusätzliche Pflichten oder Fehlermeldungen nicht erfinden.
3. Unnötige Komplexität und Bedienbrüche benennen. Konkrete einfachere oder schlüssigere Alternativen mit Gründen und Folgen anbieten. Vorlagen dürfen kritisiert werden; ihre Verbindlichkeit bleibt zu beachten.
4. Zuerst Nutzerfluss und Skizzen mit dem RE abstimmen, danach Ansichten und Zustände als klickbaren Prototyp zeigen, soweit der Auftrag nichts anderes bestimmt. Lieferumfang und Form stehen unter [Was der UI-Designer liefert](#was-der-ui-designer-liefert). Die Darstellungstiefe folgt dem Auftrag: Frühe Skizzen benötigen keine fertige visuelle Gestaltung. Ein bestimmter UI-Stack oder ein bestimmtes Designwerkzeug ist nicht vorgegeben.
5. Den Entwurf den verfügbaren Konzept-, PBI- und AK-Grundlagen zuordnen. Offene Abdeckung, Konflikte, Annahmen und Fragen direkt sichtbar halten. Ergänzende Annahmen mit vorhandener beziehungsweise nächster freier AN-ID führen; keine eigene parallele Nummerierung beginnen.
6. Die [Selbstprüfung](#selbstprüfung-vor-der-übergabe) durchführen, dann den zusammenhängenden Stand mit dem RE abgleichen und zur beauftragten Integratorprüfung übergeben. Relevante zwischenzeitliche Änderungen werden gegen den Eingabestand geprüft. Prototypfunktion und Anforderungsabdeckung getrennt bewerten; eine klickbare Ansicht belegt weder vollständige Abdeckung noch implementierte Produktfunktion.

Im Ergebnisindex genügen Eingabestand/Auftragsbeleg, verlinkte Entwürfe, deren Zuordnung, das Ergebnis der Selbstprüfung sowie offene Punkte. Eine zusätzliche umfangreiche Dokumentationsstruktur ist nicht nötig. Produktcode, führende Anforderungen und Fachmodelle gehören ohne entsprechenden Änderungsauftrag nicht zum Schreibbereich. Ein Prototyp darf im UI-Auftrag entstehen; produktive Implementierung ist gesondert zu beauftragen.

## Was der UI-Designer liefert

Stand der Abschnitte „Was der UI-Designer liefert“, „Gemeinsame Gestaltungsgrundlage“, „Qualitätsmaßstab“ und „Selbstprüfung vor der Übergabe“: Vorschlag vom 24. Dezember 2026, noch nicht vom RE bestätigt. Entschieden hat der RE am selben Tag die Reihenfolge: erst Ablauf und Skizzen, dann der Prototyp.

### Zwei Stufen

1. **Ablauf und Skizzen:** Der UI-Designer zeigt den Nutzerfluss und je Ansicht eine einfache Skizze mit Inhalt, Anordnung und Hauptaktion. Farben und Feinheiten fehlen bewusst. Der RE stimmt ab, ob Ansichten und Reihenfolge stimmen.
2. **Prototyp:** Erst wenn der RE den Ablauf bestätigt hat, entstehen alle Zustände und der klickbare Prototyp.

Beide Stufen gehören zum selben Auftrag; die Bestätigung der ersten gibt die zweite frei. Ein Hinweis zu den Skizzen führt zu einer überarbeiteten ersten Stufe und gilt nicht als Bestätigung. Stellt sich beim Prototyp heraus, dass sich Ansichten oder Reihenfolge wesentlich ändern müssen, legt der UI-Designer den geänderten Ablauf erneut vor. Der Ergebnisindex nennt die aktuelle Stufe und den Beleg der Bestätigung.

### Bestandteile

Sieben Bestandteile, alle im Ordner `entwuerfe/<konzeptreferenz>/`. Was der Auftrag ausdrücklich nicht verlangt, entfällt und wird im Ergebnisindex so genannt.

| Bestandteil | Stufe | Beantwortet die Frage |
| --- | --- | --- |
| Ergebnisindex (`README.md`) | 1, in 2 ergänzt | Auf welchem Stand beruht der Entwurf, wo liegt was, was ist offen? |
| Nutzerfluss | 1 | Wie kommt die Rolle vom Anlass zum fertigen Ergebnis, mit Einstieg, Abbruch und Rückwegen? |
| Ansichten | 1 als Skizze, 2 ausgearbeitet | Welche Ansichten gibt es, und was sieht und tut die Rolle dort? |
| Zustände je Ansicht | 2 | Wie sieht die Ansicht aus, wenn es nicht der Normalfall ist? |
| Klickbarer Prototyp | 2 | Wie fühlt sich der ganze Ablauf an? |
| Zuordnung | 1 je Ansicht, 2 je Zustand | Wo im Entwurf ist jedes Akzeptanzkriterium zu sehen? |
| Gestaltungsentscheidungen | 1 und 2 | Warum so, und welche Alternative wurde verworfen? |

- **Prototyp:** eine HTML-Datei, die ohne Installation und ohne Netz im Browser läuft. Alle Daten sind erfunden und als Beispiel erkennbar. Jede Komponente trägt eine stabile Kennung, der Prototyp zeigt seine Entwurfsfassung. Beides braucht der [Annotationsweg](#verbindliche-annotationen-in-interaktiven-ui-vorschauen).
- **Zuordnung:** eine Tabelle mit AK-ID, Ansicht und Zustand. Ein AK ohne sichtbare Stelle steht mit Grund darin, zum Beispiel „nicht sichtbar, betrifft nur die Speicherung“. Fehlen PBIs noch, wird den Regeln des Konzepts zugeordnet.
- **Gestaltungsentscheidungen:** nur solche, bei denen es eine ernsthafte Alternative gab, je ein bis zwei Sätze.

## Gemeinsame Gestaltungsgrundlage

Mehrere Features sollen sich wie eine Anwendung bedienen lassen. Dafür führt das Fachprojekt eine gemeinsame Datei `ui-design/gestaltung.md`. Sie hält kurz fest:

- Zielgeräte und Nutzungssituation, zum Beispiel Schreibtisch oder unterwegs.
- Farben, Schrift, Abstände und Sprachstil, mit Quelle.
- Wiederkehrende Muster: Navigation, Liste, Formular, Pflichtfeld, Fehlermeldung, Rückfrage vor dem Löschen, Erfolgsmeldung.

Fehlt sie, leitet der UI-Designer sie im ersten Auftrag aus den Vorlagen ab. Ohne Vorlagen schlägt er einen schlichten, neutralen Stil vor. Der Vorschlag bleibt als solcher gekennzeichnet, bis der RE ihn bestätigt. Spätere Entwürfe verwenden vorhandene Muster wieder. Braucht ein Feature ein neues oder abweichendes Muster, begründet der UI-Designer das und schlägt die Ergänzung vor; er ändert bestätigte Muster nicht nebenbei. `gestaltung.md` gehört damit neben dem Entwurfsordner zu seinem Schreibbereich.

## Qualitätsmaßstab

Ein Entwurf ist gut, wenn der RE diese Punkte abhaken kann:

- **Aufgabe:** Die Rolle erledigt ihre Tätigkeit in einem durchgehenden Ablauf.
  - Jede Ansicht hat einen erkennbaren Zweck und eine Hauptaktion.
  - Was nicht zur Aufgabe beiträgt, fehlt.
- **Orientierung:** Es ist immer erkennbar, wo man ist, was als Nächstes kommt und ob etwas gespeichert ist.
- **Zustände:** Alle Zustände, die eintreten können, sind gezeigt.
  - leer, gefüllt, sehr viele oder sehr lange Inhalte
  - Laden, Fehler, Erfolg
  - gesperrt oder ohne Berechtigung
- **Fehler:** Fehler werden möglichst verhindert.
  - Eine Meldung steht an der betroffenen Stelle und sagt, wie es weitergeht.
  - Eingaben bleiben erhalten.
  - Folgenschwere Aktionen lassen sich zurücknehmen oder werden vorher bestätigt.
- **Sprache:** Beschriftungen verwenden die Begriffe des Fachmodells. Dasselbe heißt überall gleich.
- **Einheitlichkeit:** Gleiche Aufgaben sehen gleich aus und funktionieren gleich, auch über Features hinweg.
- **Barrierefreiheit:** Zielwert ist [WCAG 2.2](https://www.w3.org/TR/WCAG22/) Stufe AA, wenn das Projekt nichts anderes festlegt.
  - Alles ist mit der Tastatur bedienbar, der Fokus ist sichtbar.
  - Bedeutung hängt nie allein an der Farbe, der Kontrast reicht aus.
  - Jedes Feld hat eine dauerhaft sichtbare Beschriftung.
- **Geräte:** Der Ablauf funktioniert auf den Zielgeräten aus `gestaltung.md`. Ohne Festlegung werden eine schmale und eine breite Ansicht gezeigt.
- **Treue:** Der Entwurf zeigt nichts, was Konzept oder AK widerspricht. Zusätzliche Felder, Regeln oder Pflichten sind als Vorschlag oder Annahme mit AN-ID erkennbar.

Der Maßstab beschreibt den Entwurf. Er erzeugt keine neuen Akzeptanzkriterien und keine Pflichten für das Produkt.

## Selbstprüfung vor der Übergabe

Vor der Vorlage der Skizzen prüft der UI-Designer, ob der Ablauf vollständig ist: Einstieg, Abschluss, Abbruch und Rückwege sind gezeigt, und jedes AK mit sichtbarer Wirkung hat eine Ansicht.

Den Prototyp übergibt er erst, wenn er ihn selbst im Browser benutzt hat:

1. Den Ablauf vom Einstieg bis zum Abschluss durchgehen, dazu mindestens einen Abbruch und einen Fehlerfall.
2. Den Ablauf schmal, breit und nur mit der Tastatur wiederholen.
3. Jedes AK an der Stelle aufsuchen, die in der Zuordnung steht.
4. Den Qualitätsmaßstab Punkt für Punkt prüfen und Mängel beheben.

Im Ergebnisindex steht kurz, was geprüft wurde, was nicht prüfbar war und welche Mängel bleiben. „Geprüft“ heißt tatsächlich ausgeführt. Die Selbstprüfung ersetzt weder den Blick des RE noch die Integratorprüfung.

## Rückmeldungen und Zuständigkeiten

| Befund | Zuständiger Weg |
| --- | --- |
| Gestaltungsentscheidung innerhalb bestätigter Anforderungen | UI-Designer löst sie im eigenen Auftrag und macht relevante Gründe nachvollziehbar. |
| Widersprüchliche oder unklare PBI-/AK-Beschreibung | Requirements Designer prüft die Beschreibung; der UI-Designer zeigt betroffene Stelle und Auswirkung. |
| Neue fachliche Regel, Umfangsänderung oder Zielkonflikt | Analyst klärt mit RE; nicht auflösbare fachliche Konflikte und Prioritäten gehen an den PO. |
| UI weicht von bestätigter Anforderung ab | Integrator gibt den Befund an den UI-Designer zurück. |
| PBI/AK widersprechen Konzept oder bereits bestätigter UI-Festlegung | Integrator gibt eindeutig lösbare Beschreibungskorrekturen an den Requirements Designer; offene Fachentscheidungen an Analyst/RE. |
| Gemischter Befund | Unabhängig bearbeitbare Anteile trennen; weder ganze Arbeit unnötig stoppen noch eine Fachentscheidung als bloße Textkorrektur behandeln. |

Jede Rückmeldung nennt den betroffenen Stand, den konkreten Bruch und seine Folge; wenn möglich mit Lösungsvorschlag. Außerhalb des verbindlichen Annotationswegs erzeugt sie keinen automatischen Folgeauftrag. Komponentenannotation im bestehenden UI-Auftrag beauftragt unmittelbar dessen Bearbeitung, jedoch keine andere Rolle oder Umfangserweiterung. Innerhalb eines bestehenden unveränderten Auftrags sind eindeutige Korrekturen direkt möglich. Fehlt der passende Auftrag oder ändert sich eine tragende Grundlage, wird die nötige Beauftragung beziehungsweise Umfangsanpassung mit dem RE geklärt. Unabhängige Arbeiten dürfen weiterlaufen.

Der Integrator prüft die gemeinsame Schlüssigkeit von Konzept, PBIs, AK und UI einschließlich vorhandener fachlicher Regeln, Modelle und Entscheidungen. Ein UI-Entwurf ist keine automatische neue Quelle verbindlicher Fachregeln. Der Junior-Review bleibt davon getrennt und erhält weiterhin ausschließlich sein begrenztes Feature-/PBI-/AK-Paket.

## Parallelität und Sichtbarkeit

Für UI-Arbeit gelten eigene auftragsbezogene Branches und Worktrees sowie benannte Schreibbereiche nach den [Branch- und Merge-Regeln](branch-und-merge-regeln.md). Der Ergebnisordner allein verhindert keine Dateikonflikte. Im Auftrag werden Konzeptreferenz, Ergebnisort und die tatsächliche Arbeitskopie festgehalten.

Die [Workerübersicht](worker-uebersicht.md) führt den realen Lauf als `UI-Designer`, den PBI-/AK-Lauf als `Requirements Designer`. Bestehende historische Laufdaten werden nicht rückwirkend umbenannt. Die führende Session koordiniert Issuephasen; ein paralleler UI-Auftrag überschreibt keine Phase eigenständig. Der bestehende Phasenkatalog erhält durch die neue Rolle kein zusätzliches Label und keine automatische Startbefugnis aus Labels.

Visualisierungsprüfung: Der Rollengraph im [Playbook](playbook.md#requirements-design-und-ui-design) zeigt die getrennten Beauftragungen und Rückwege. Die konkrete UI-Arbeit liefert eigene zum Konzept passende Flüsse und Ansichten. Eine methodische Rollendefinition ist noch kein praktischer Wirksamkeitsnachweis.

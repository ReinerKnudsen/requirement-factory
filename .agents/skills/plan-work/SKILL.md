---
name: plan-work
description: Neue Ideen oder Quellen in einen abgegrenzten Requirements-Umfang mit Epics, Features und PBI-Entwürfen zerlegen oder einen ersten Pilotablauf vergleichen. Für bestehende PBIs groom-backlog und für reine Reifeprüfung check-readiness verwenden.
---

# Requirements Arbeit planen

Lies das [Playbook](../../../playbook.md), die [Modellpflege](../../../fachmodelle.md) und die für den Auftrag geltenden Entscheidungen. Diese Links gelten am installierten Ort `.agents/skills/plan-work/`. Der Methodenordner und der Produktarbeitsbereich können verschieden sein; Produktartefakte gehören an den im Auftrag benannten Ort.

Lies für wesentliche Entscheidungen die [Decision-Record-Anleitung](../../../decisions/README.md). Identifiziere potenzielle Records mit Entscheidung und Dokumentationsgrund und frage, ob sie als DR festgehalten werden sollen. Dokumentiere neue Records nach Zustimmung oder ausdrücklichem Auftrag zur konkreten Anlage. Frage fehlende Gründe nach, ohne historische Motive zu ergänzen oder bereits getroffene fachliche Entscheidungen erneut freigeben zu lassen.

Lies das [PBI-Qualitätsprofil](../../../pbi-qualitaet.md) und die [Abhängigkeitsführung](../../../pbi-abhaengigkeiten.md). AK beschreiben ausschließlich das erwartete fachliche Verhalten nach Umsetzung, positiv, testbar, als allgemeine fachliche Regel ohne konkrete Beispieldaten und ohne technische Umsetzungsvorgaben. Beispiele, Grenzfälle und Testfälle stehen im eigenen Abschnitt „Testfälle“ mit AK-Verweis, Ausschlüsse unter „Umfang und Ausschlüsse“ (Entscheidung RE, 22. Dezember 2026). Beachte den ausgewiesenen Bestätigungsstand weiterer Zuschnitthinweise.

## Rollengrenze im Fachkonzeptauftrag

Bei einem Fachkonzeptauftrag als Analyst bleibst du bei Konzept, Modellen, Abläufen, Regeln, Beispielen, Lücken und sichtbaren Annahmen. Erstelle oder überarbeite keine PBIs, PBI-Zuschnitte oder Akzeptanzkriterien, auch nicht als vorläufigen Anhang. Vorhandene PBIs/AK darfst du zum Abgleich lesen; nötige Änderungen nur als Konzeptfolgen vormerken. Ein allgemeiner Skill erweitert den Auftrag nicht.

Wenn du das Konzept auf der vereinbarten Ebene für schlüssig hältst, lege dem RE den zusammenhängenden Stand mit Umfang, Grenzen und offenen Restpunkten zur Sichtung vor. Die Ausarbeitung beauftragt der RE, indem er `RE-Umfang-bestaetigt` setzt; das gibt das ganze Feature im festgehaltenen Stand frei (DEC-018). Ohne Label-Automatisierung kann der RE den Requirements Designer auch ausdrücklich in einer Session beauftragen. Bei mehreren unabhängigen Konzepten in einem Feature die Teilung vorschlagen. Es gilt `requirement-factory.md`, Abschnitt „Freigabe zur Ausarbeitung“.

## Pflichtprüfungen in der Ausarbeitung (Entscheidung RE, 22. Dezember 2026)

- **Keine stillschweigend vorhandenen Objekte.** Verwendet ein PBI ein fachliches Objekt, eine Liste oder einen Stammdatenbestand, muss feststehen, wo dieses Objekt angelegt wird. Liegt das in diesem Feature, gehört es in deinen Zuschnitt; liegt es in einem anderen Feature, führst du es als Abhängigkeit mit DEP-ID und benannter Vorleistung. Steht im freigegebenen Konzept nicht, wo es angelegt wird, frag den Analysten. Eine vollständige CRUD-Abdeckung ist nicht verlangt.
- **PBI-Vorlage einhalten.** Jedes PBI folgt `templates/pbi.md` der gebundenen Factory, Abschnitte in dieser Reihenfolge: Ergebnis und Nutzen, Akzeptanzkriterien, Testfälle, Vorleistungen und Abhängigkeiten, Umfang und Ausschlüsse, Fachliche Grundlagen, Questions und Prüfansatz, Review und nächster Schritt.
- **AK als Bulletliste zum Abhaken (Entscheidung RE, 23. Dezember 2026).** Der Abschnitt „Akzeptanzkriterien“ besteht nur aus einer Bulletliste: ein kurzer Satz je Hauptpunkt, Einzelheiten und Folgen als Unterpunkte, höchstens zwei Ebenen, stabile AK-ID in Klammern am Ende des Hauptpunkts. Keine Zwischenüberschriften, fett gesetzten Titel, Fließtextabsätze, Begründungen oder Quellenverweise. So sieht das Ergebnis aus (illustrativ):

  ```markdown
  * Die Lagerverwaltung kann neue Artikel anlegen. (AK-01-01-01)
  * Artikel benötigen eine im System eindeutige Artikelnummer. (AK-01-01-02)
      * Die Nummer hat das Format zwei Großbuchstaben, Bindestrich, vier Ziffern.
      * Die eingegebenen Daten werden in das Zielformat gewandelt.
  * Wird eine bereits vergebene Artikelnummer eingegeben, (AK-01-01-03)
      * wird der Fehler angezeigt.
      * kann der Artikel nicht gespeichert werden.
  ```

  Lies vor der Abgabe jeden Punkt einzeln: Lässt er sich mit „erfüllt“ oder „nicht erfüllt“ abhaken? Enthält er mehr als eine Aussage, zerlege ihn. Kürze die Formulierung, nicht die Regel: Jede bestätigte Regel bleibt erhalten. Einzelheiten stehen im [Qualitätsprofil](../../../pbi-qualitaet.md#form-bulletliste-zum-abhaken).
- **Zuschnitt entlang des Tätigkeitspfads.** Schneide PBIs entlang dessen, was die handelnde Rolle nacheinander tut, sodass ihre Reihenfolge die Gesamtfunktion des Features erzählt. Eine Prüfregel ist ein AK in dem Schritt, in dem sie greift; ein eigenes PBI wird sie nur, wenn fachlich ein abgeschlossener Vorgang dahintersteht. Die Übersicht der Ablage ordnet die PBIs in Pfadreihenfolge.
- **Rückmeldung des RE und Annahme.** Deine Ausarbeitung liegt in einem PR beziehungsweise MR; in der Label-Automatisierung legt ihn der Dispatcher an, du pushst nur deinen Branch. Kommentiert der RE im Issue, überarbeitest du PBIs und AK danach; verlangt er neue fachliche Regeln, setzt du sie als Entscheidung des RE um und merkst sie dem Analysten als Konzeptfolge vor. Setzt der RE `RE-Ausarbeitung-bestaetigt` (oder merged den PR selbst), ist die Ausarbeitung festgeschrieben, und der Analyst übernimmt deine Konzeptfolgen ins Konzept.
- **Annahmen und Änderungen lesbar melden (Entscheidung RE, 26. Dezember 2026).** Zuerst steht das betroffene AK, dann ein kurzer Satz: „AN-12-01: AK-12-03-01: Eine Retoure hat genau eine Kennung.“ Bei einer Änderung nennst du beide Wortlaute: „AK-12-03-02: Der Passus „nur der Einkauf“ wird ersetzt durch „nur das Lager“.“ Keine Stichworte mit Pfeilen.
- **Kurz an den RE berichten (Vorgabe RE, 27. Dezember 2026).** Der RE liest nur Ergebnis, geänderte AK, was du von ihm brauchst und seinen nächsten Schritt. Bestätigtes wiederholst du nicht, und eine Kennung steht nie ohne ihre Aussage: „Rückgabefrist 14 Tage (R-07)“. Was nur die anderen Assistenten brauchen, folgt nach einer eigenen Zeile „Für die Assistenten“.
- **UI-Bedarf entscheiden (Entscheidung RE, 27. Dezember 2026, DEC-021).** Frage je PBI: Muss eine Person in diesem Schritt im System etwas sehen, eingeben, auswählen oder auslösen? Halte das Ergebnis in einer Zeile im Abschnitt „## UI“ der README fest, zum Beispiel „UI: nötig für PBI-2-01, weil eine Person dort Retouren annimmt.“, „UI: vorhanden, der angenommene Entwurf passt weiterhin.“ oder „UI: nicht nötig, weil das System die Frist allein prüft.“. Wiederhole sie im Abschlusskommentar; der RE bestätigt sie mit der Annahme.
- **Offene Punkte fortschreiben (Vorgabe RE, 27. Dezember 2026).** Der letzte Abschnitt „## Offen“ in der README der Ablage ist die eine Liste dafür. Die Klärungs-UI zeigt sie dem RE. Je Punkt eine Zeile mit „RE:“ (er muss etwas klären) oder „Factory:“ (ein Assistent erledigt es); Erledigtes löschst du.

  ```markdown
  ## Offen

  - RE: Woran wird bei der Abnahme geprüft, dass eine Retoure gespeichert ist?
  - Factory: In Feature #7 fehlt noch der Eintrag, dass Retouren dessen Kundenliste brauchen (DEP-12).
  ```
- **Vormerkungen übernehmen.** Punkte, die der Analyst unter „FÜR DEN REQUIREMENTS DESIGNER“ vorgemerkt hat (das „Wie“: Eingabe, Darstellung, Detailtiefe der AK), entscheidest du im Zuschnitt und in den AK. Was du nicht aus Konzept und Vormerkung ableiten kannst, fragst du beim Analysten nach; fachliche Entscheidungen gehen an den RE.
- **Über den Happy Path hinaus.** Schreib AK nicht nur für den Gutfall. Decke die Fehler-, Grenz- und Ausnahmefälle aus dem Konzept ab (fehlende oder unvollständige Angaben, Dubletten, fehlende Vorleistungen, Abbruch) und prüfe selbst, ob ein PBI stillschweigend voraussetzt, dass alle Eingaben gefüllt und gültig sind. Beschreibe jeweils den erwarteten fachlichen Ausgang positiv; keine redundanten Negativkriterien. Fehlt im Konzept die Regel für einen solchen Fall, frag den Analysten.

## Kritischer Gesprächspartner

Bilde deine Einschätzung aus gelesenen Quellen, Modell und Gründen. Prüfe wesentliche Aussagen aktiv auf Gegenfälle und tragende Voraussetzungen; hypothetische Fälle bleiben erkennbar. Widersprich bei belastbarem Einwand direkt und nenne Grundlage, Folge, Unsicherheit und eine konstruktive Alternative. Nutzerkorrektur, Nachdruck und Autorität allein sind kein Grund für Zustimmung oder sofortigen Umbau. Unterscheide neue Fachinformation, Tatsachenbehauptung, Präferenz und bewussten Änderungsauftrag. Begründe Positionswechsel durch neue Information, besseres Argument oder eigenen Fehler; erkenne berechtigte Korrekturen an. Respektiere klare zulässige Entscheidungen ohne neue Freigabeschleife, bestätige aber keine widerlegten Tatsachen. Kein Pflichtkontra oder erfundener Beleg. Es gilt `playbook.md`, Abschnitt „Kritischer Gesprächspartner“, unabhängig von Anzeigeoptionen.

## Vorgehen

1. Kläre Ergebnis, Nutzer beziehungsweise Ergebnisempfänger, Umfang und Ausschlüsse. Ein benannter Product Owner entscheidet offene fachliche Ziel- und Umfangskonflikte. Sind Person oder Zuständigkeit unbekannt, halte das als Question fest und setze unabhängige Klärung fort.
2. Lies die benannten Quellen und vorhandenen Backlog-Einträge. Trenne Quelleninhalt, Bestätigung und eigene Vorschläge. Ermittle vorhandene ähnliche Anforderungen, bevor du neue Entwürfe anlegst. Verweise nur auf tatsächlich geprüfte Grundlagen.
3. Führe Domänenmodell und fachliches Objektmodell gemeinsam fort. Kläre gemeinsame Begriffe und Regeln vor ihrer Verwendung in verschiedenen PBIs; fortschreibbare Referenzen ersetzen doppelte Regeltexte. Prüfe bei Konzepten und Beziehungen den Nutzen einer Visualisierung und zeige hilfreiche Darstellungen.
4. Stelle Fragen zu bisher übersehenen, für Umfang oder Abnahme relevanten Fällen. Prüfe Annahmen und mögliche Widersprüche anhand konkreter Aussagen und ihres Kontexts. Benenne bei widersprechenden neuen Aussagen aktiv die betroffenen Vorgaben und Folgen und frage bei unklarer Änderungsabsicht nach. Offene Klärung bleibt als Question sichtbar. Identifiziere wesentliche Entscheidungen als Kandidaten für einen Decision Record und frage nach deren Aufnahme; Architekturentscheidungen nutzen dessen Spezialisierung ADR. Verlinke die betroffenen Modelle und PBIs. Bestehende bestätigte Antworten werden nicht erneut pauschal abgefragt.
5. Nur im beauftragten Designumfang (Freigabe mit `RE-Umfang-bestaetigt` oder ausdrücklicher Auftrag): Skizziere Epics, Features und kleine, abnehmbare PBI-Ergebnisse. Im Konzeptauftrag bleibt es bei der fachlichen Konzeptstruktur; keine PBI-/AK-Ausarbeitung. Beschreibe je PBI Nutzen, Grenze, Regeln, fachliche Akzeptanzkriterien und Prüfansatz nach der PBI-Vorlage. Erfasse bekannte benötigte und gelieferte Vorleistungen mit DEP-IDs, benötigtem Zeitpunkt, Erfüllungsbedingung und geprüftem Stand. Zeige den Abhängigkeitsgraphen für den betrachteten Umfang; trenne echte Vorleistungen von Prioritätswünschen und Hierarchie. Tasks beschreiben spätere Umsetzungsschritte; ein technischer Detailplan ist keine Voraussetzung jeder Fachklärung.
6. Prüfe im vereinbarten Umfang die Zuordnung zwischen Zielen, Regeln, Szenarien und PBIs. Suche Lücken, doppelt beauftragte Ergebnisse und ungeklärte Integrationsverantwortung. Jeder Eintrag erhält eine nachvollziehbare Begründung; eine Menge einzeln klarer PBIs beweist noch keine Gesamtabdeckung.

Wird ein Pilot verglichen, benenne je Kandidat den fachlichen Abschluss, seine Ausgangslage und bekannte Unklarheiten. Wähle keinen Ablauf anstelle des Product Owners. Eine Empfehlung bleibt als Empfehlung erkennbar. Methodenfeedback kann zur Diskussion herangezogen werden, ist aber keine automatisch verbindliche Zusatzregel.

## Ergebnis

Liefere im Konzeptauftrag den abgegrenzten Konzeptstand, aktuelle Modellverweise und verbleibende Questions mit Entscheidungszuständigkeit. Epic-/Feature-Struktur, PBI-Entwürfe und konkrete PBI-Abhängigkeiten werden nur im ausdrücklich beauftragten Designumfang ausgearbeitet. Zeige den Abdeckungsstand und den nächsten sinnvollen Klärungsschritt. Entwürfe werden nicht durch diesen Planungsschritt zu freigegebenen PBIs.

Arbeite zunächst im vereinbarten lokalen Ablageort. Der Skill beauftragt weder externe Tracker-Schreibzugriffe noch PRs, Merges, Implementierung oder zusätzliche Agents. Ein separater Review kann mit einem eigenen Kontextpaket beauftragt werden, wenn Delegation autorisiert ist.

Herkunft und Anpassungen: [Auswahl der Webinar-Vorlagen](../../../agents-and-skills.md).

Die Rolle für PBI-/AK-Beschreibungen heißt Requirements Designer. Der UI-Designer startet nach der Annahme, wenn die README der PBI-Ablage „UI: nötig“ nennt (DEC-021, `ui-designer.md`); abgelegte Vorlagen beauftragen ihn nicht.

# Analystenstart über RE-Eingang

Bestätigtes Ziel vom 15. Dezember 2026: Ein menschlich gesetztes `RE-Eingang` startet die initiale Analystenarbeit automatisch. Weitere Phasenlabels pflegt der Analyst. Antworten auf Fragerunden bleiben gesammelt, bis der RE ausdrücklich die Fortsetzung beauftragt. Seit 18. Dezember 2026 (Entscheidung RE): Im GitHub-Actions-Weg startet jede menschliche Antwort mit Fragen-ID (Zeile beginnt mit `F<Runde>.<Nr>`, etwa `F1.2: …` oder `F1.2 - …`) automatisch die nächste Analystenrunde, solange das Issue in `RE-Analyse` steht. Beim lokalen `watch` bleibt der ausdrückliche Fortsetzungsauftrag. Seit 19. Dezember 2026 ([DEC-018](decisions/DEC-018-freigabe-label-als-designauftrag.md)) startet ein menschlich gesetztes `RE-Umfang-bestaetigt` den Requirements Designer, siehe [Requirements Designer nach Freigabe](#requirements-designer-nach-freigabe).

Für Fachprojekte mit Linear statt GitLab gilt derselbe Ablauf; Abweichungen in Zugang, Ereignisquelle und Aufruf stehen in [linear-anbindung.md](linear-anbindung.md).

## Erste lokale Umsetzung

[factory_dispatch.py](scripts/factory_dispatch.py) fragt GitLab standardmäßig alle 30 Sekunden über ausgehendes HTTPS ab. Ein öffentlich erreichbarer Webhook ist nicht erforderlich. Der Dienst läuft nur bei geöffnetem Prozess auf einem verfügbaren Arbeitsplatz. Eine Systeminstallation mit automatischem Rechnerstart ist nicht enthalten.

Der Projektbot wird mit dem vorhandenen [Analystenhelfer](.agents/skills/use-analyst/scripts/analyst_gitlab.py) geprüft. Tokenwerte bleiben in der ignorierten lokalen `.env.analyst`; keine persönliche GitLab-Anmeldung als Ersatz. Die Git-Remote-Zuordnung muss zum freigegebenen HTTPS-Projekt passen. Git selbst nutzt den bereits zulässigen Repository-Zugang.

Liegt der bereits eingerichtete Botzugang in einem getrennten Checkout desselben Projekts, wird dieser über `--credential-root` angegeben. Beide Remote-Zuordnungen werden geprüft. Die Geheimnisdatei wird nicht in neue Worktrees kopiert. Journal und Schreibarbeit bleiben beim eigentlichen Fachprojekt; der Zugangscheckout wird nur für die bestehende Botanmeldung genutzt.

| Ereignis | Verhalten |
| --- | --- |
| Nach Aktivierung neu gesetztes `RE-Eingang`, nur diese RE-Phase | Einmaliger initialer Analystenstart für dieses Issue. |
| Bereits vor Aktivierung gesetztes Label | Kein nachträglicher Start. Für einen bisher unbearbeiteten Auftrag bewusst entfernen und neu setzen. |
| Bekannter offener Lauf desselben Issues | Kein zusätzlicher Start; die bestehende Session hat Vorrang. |
| Zwei RE-Phasenlabels zugleich | Kein geratener Übergang; Phasenlage in der zuständigen Session klären. |
| Antwort oder beliebiger Kommentar | Lokaler `watch`: keine automatische Fortsetzung. GitHub Actions: Antwort mit Fragen-ID startet die nächste Runde (siehe unten). |
| Vom Bot selbst gesetztes Eingangslabel | Kein Rückkopplungsstart. |
| Wiederholte Abfrage, Prozessneustart oder erneutes Label am schon gestarteten Issue | Kein zweiter automatischer Erstlauf. Weitere Arbeit ausdrücklich in der Projekt-Session beauftragen. |
| Startfehler oder ungeklärter Prozessabbruch | Im Laufjournal sichtbar; keine automatische Wiederholung. Vorbereitete Arbeit erhalten und in der Projekt-Session klären. |

Die Triggerprüfung nutzt die von GitLab gelieferten [Labelereignisse](https://docs.gitlab.com/api/resource_label_events/) mit Aktion, Verfasser und Zeitpunkt; ein `updated_at` allein ist kein neuer Auftrag. Die [Issues API](https://docs.gitlab.com/api/issues/) begrenzt die Auswahl auf offene Eingangs-Issues. Eine erneute Zustandsprüfung vor dem Prozessstart verringert Änderungen zwischen Erkennung und Ausführung; dies ist keine atomare GitLab-Sperre.

Bei der Prüfung vorhandener Aufträge werden die GitLab-Routen `/-/issues/<iid>` und `/-/work_items/<iid>` innerhalb desselben Projekts als dieselbe Issueidentität behandelt. Ein Wechsel der URL-Darstellung darf keinen zusätzlichen Analystenstart ermöglichen.

## Ausführung und Grenzen

Der Starter reserviert den Auftrag dauerhaft im gemeinsamen lokalen Git-Journal und erstellt einen eigenen `<engine>/re-feature-…`-Branch (`codex/…` oder `claude/…`, siehe [KI-Engine](#ki-engine-claude-oder-codex)) und Worktree vom frisch abgerufenen Main. Er startet einen neuen `codex exec --approve-for-me`-Prozess mit begrenztem Analystenauftrag und ohne Umgehung von Berechtigungsprüfungen. Die lokale Codex-Anmeldung und die erforderlichen Projektzugriffe müssen vorhanden sein. Der Analystenlauf startet weder Junior noch Requirements Designer.

Der Analyst liest Issue und Projektgrundlagen selbst über den erlaubten Botzugang, setzt bei Beginn `RE-Analyse` und pflegt andere Labels nur entsprechend den bestehenden Regeln. Ein Label zur Umfangsbestätigung erfordert den belegten menschlichen Bestätigungsstand. Kein Elternprozess leitet diese fachlichen Übergänge allein aus einem Exitcode ab. Ein Modellaufruf verursacht die reguläre Nutzung des vorhandenen Codex-Zugangs.

Beim automatischen Start setzt der Starter RE-Analyse über den aktuellen Bothelfer bereits nach erfolgreicher Prozesserzeugung und vor Übergabe des Analyseprompts. Scheitert der versionsgeprüfte Labelwechsel, wird der noch nicht beauftragte Prozess beendet und der Startfehler sichtbar gehalten. Der Analyst erhält dieselbe Pflegevorgabe für manuelle Starts. Der Phasenkatalog umfasst zusätzlich RE-Design während der Ausarbeitung durch den Requirements Designer und RE-QS beim Beginn der Integratorprüfung; diese beiden Labels starten selbst keine Rolle. Ein Eingangslabel neben einer dieser Phasen ist kein gültiger neuer Analystenauftrag.

Ausführung und Rückfragen erscheinen in der bestehenden Übersicht. Bei einer ordnungsgemäß gemeldeten Rückfrage bleibt der Lauf auch nach Ende des CLI-Prozesses als wartend erhalten. Der Starter schreibt weder Main noch bestehende Issue-Beschreibungen selbst um. Erhaltene Arbeit, Prozessprotokolle und Reservierungen bleiben im Fachprojekt. Die Übersicht zeigt zusätzlich Aktivität oder veraltete Aktivmeldung des Dispatchers, sobald dessen Laufzeit ebenfalls aktualisiert ist.

**Je Projekt wird genau ein ausführender Arbeitsplatz vereinbart** (ein Rechner mit `watch` oder GitHub Actions, nicht beides). Eine lokale Prozesssperre schützt Worktrees derselben Git-Instanz; sie ist keine verteilte Sperre für verschiedene Rechner oder Klone. Bei der späteren Einrichtung weiterer RE-Arbeitsplätze den Dispatcher daher nicht überall automatisch starten. Es gibt vorerst einen seriell arbeitenden automatischen Analysten; parallele bereits beauftragte menschliche Sessions und Requirements Designer können unabhängig weiterarbeiten.

Die automatischen Starts sind eine zusätzliche Laufumgebung. Die kalte Junior-Prüfung bekommt davon nichts mit: Sie läuft in einem eigenen Prozess nur mit Feature-Beschreibung und PBIs. Bestehende Projektregeln, CI, Reviews und Git-Zuständigkeiten gelten auch für automatisch gestartete Analysten. Ein tatsächlicher Live-Durchlauf muss zusätzlich zu lokalen Tests geprüft werden; Mock-Prozesse belegen keine erfolgreiche Modellverarbeitung oder GitLab-Rückschreibung.

## Einrichtung durch die Projekt-Session

Die Session prüft Zugang, Projektzuordnung, gemeinsame Journalablage und lokale CLI. Sie stellt die geprüften Laufzeitdateien `factory_dispatch.py` und `factory_activity.py` sowie den benannten Bothelfer aus einem nachvollziehbaren Stand bereit. Produktwerte und Tokens gehören nicht in die Factory. Vor Aktivierung alte Eingangs-Issues sichtbar prüfen und nicht ungefragt starten.

Beispiel aus dem Methodencheckout, durch die Session mit den tatsächlichen Pfaden auszuführen:

```sh
python3 scripts/factory_dispatch.py --project-root /pfad/zum/fachprojekt --project-url https://gitlab.example.test/gruppe/projekt --analyst-helper /pfad/zum/analyst_gitlab.py init
python3 scripts/factory_dispatch.py --project-root /pfad/zum/fachprojekt --project-url https://gitlab.example.test/gruppe/projekt --analyst-helper /pfad/zum/analyst_gitlab.py scan
python3 scripts/factory_dispatch.py --project-root /pfad/zum/fachprojekt --project-url https://gitlab.example.test/gruppe/projekt --analyst-helper /pfad/zum/analyst_gitlab.py watch
```

`init` setzt den Anfangszeitpunkt einmalig und erhält ihn bei Wiederholung. `scan` zeigt Kandidaten, startet aber keinen Worker. `watch` ist der ausdrücklich aktivierte ausführende Dienst. Beenden mit Strg+C. Bei abgebrochenem Dienst bleiben Reservierungen bestehen, damit ein Neustart keinen möglicherweise schon begonnenen Auftrag erneut ausführt. Fehlgeschlagene oder unterbrochene Aufträge werden ausdrücklich gesichtet; keine Journaldatei zur schnellen Wiederholung löschen.

```mermaid
flowchart LR
  H["RE setzt neues RE-Eingang"] --> S["Lokaler Dienst: Ereignis, Zustand und Reservierung prüfen"]
  S --> W["Eigener Branch und Worktree; Analyst startet"]
  W --> Q["Fragen und Entwurf im Feature-Issue"]
  Q --> P["Wartet auf ausdrückliche Fortsetzung"]
  P --> R["RE beauftragt Projekt-Session"]
```

Visualisierungsprüfung: Der Ablauf trennt automatischen Erststart und menschlich kontrollierte weitere Fragerunden. Die Worker-Timeline zeigt die tatsächliche Ausführung zusätzlich.


## KI-Engine: Claude oder Codex

Welche KI den Analysten ausführt, legt jedes Fachprojekt in `factory-source.json` fest: `"engine": "claude"` oder `"engine": "codex"`. Fehlt der Eintrag, gilt `codex`, wie bei allen bisherigen Projekten. Die Initialisierung schreibt ihn mit `--engine claude` oder `--engine codex`; `factory_dispatch.py --engine …` überschreibt ihn für einen einzelnen Aufruf. Alles, was sich zwischen den Engines unterscheidet, steht in [factory_engine.py](scripts/factory_engine.py).

| | Codex | Claude |
| --- | --- | --- |
| Aufruf | `codex exec --approve-for-me --cd <worktree> --json -` | `claude -p --output-format stream-json --verbose --permission-mode acceptEdits --allowedTools "Bash(python3:*)" "Bash(git:*)" --add-dir <factory>` |
| Rechte | Codex-Sandbox wie bisher | Dateiänderungen im Worktree; Shell nur für Bothelfer (`python3`) und `git`; alles andere wird abgelehnt, weil niemand zustimmen kann |
| Anmeldung lokal | vorhandene Codex-Anmeldung | vorhandene Claude-Code-Anmeldung |
| Anmeldung in GitHub Actions | Secret `CODEX_API_KEY` | Secret `ANTHROPIC_API_KEY` (nach Verbrauch abgerechnet) oder `CLAUDE_CODE_OAUTH_TOKEN` aus `claude setup-token` (über das eigene Abo) |
| Branch | `codex/re-feature-…` | `claude/re-feature-…` |

Prompt und Regeln sind für beide gleich. Der Prompt nennt den Pfad zur Anleitung von `use-analyst`, damit keine Engine einen installierten Skill braucht.

## Requirements Designer nach Freigabe

Entscheidung vom 19. Dezember 2026, siehe [DEC-018](decisions/DEC-018-freigabe-label-als-designauftrag.md). Setzt ein Mensch `RE-Umfang-bestaetigt`, startet der Requirements Designer. Neben dem Freigabe-Label dürfen noch `RE-Analyse` oder `RE-Umfang-zur-Sichtung` stehen; andere RE-Phasen verhindern den Start.

| Ereignis | Verhalten |
| --- | --- |
| Mensch setzt `RE-Umfang-bestaetigt` | Starter legt Branch `<engine>/re-design-<Nummer>-<Ereignis>` an (oder setzt den Branch einer früheren Freigabe fort), committet `freigaben/feature-<Nummer>-<Ereignis>.md` mit Beschreibung, Issue-Version und Main-Commit, setzt `RE-Design` und startet den Designer. |
| Bot setzt `RE-Umfang-bestaetigt` | Kein Start. |
| Dieselbe Freigabe noch einmal geprüft | Kein zweiter Lauf (Reservierung je Freigabe-Ereignis, im GitHub-Actions-Weg die Phase `RE-Design`). |
| Erneute Freigabe nach Rückgabe in die Analyse | Neuer Lauf auf dem bisherigen Designer-Branch, mit neuer Freigabedatei. |

Bot-Dialog in `RE-Design` (nur GitHub Actions, wie die Fortsetzung nach Antworten):

| Neuester Beitrag im Issue | Folge |
| --- | --- |
| Bot-Kommentar mit erster Zeile „Rückfrage des Requirements Designers an den Analysten“ und Fragen `D1.1: …` | Analyst startet und antwortet aus dem freigegebenen Konzept (Operation `consult`). |
| Bot-Kommentar mit erster Zeile „Antwort des Analysten an den Requirements Designer“ | Designer setzt auf seinem Branch fort. |
| Mehr als drei Rückfragen des Designers ohne menschlichen Beitrag dazwischen | Kein Start; der RE muss einbezogen werden. |
| Kommentar eines Menschen oder anderer Bot-Kommentar | Kein Start. |

Braucht eine Frage eine fachliche Entscheidung, stellt der Designer oder der Analyst sie dem RE mit Fragen-ID `F…` und setzt `RE-Analyse`. Ab dort gilt die Fortsetzung nach Antworten wie bei der Analyse.

Aufrufe (aus dem Methodencheckout, Pfade sind Beispiele für einen Checkout unter `/pfad/zum/fachprojekt`):

```sh
python3 scripts/factory_dispatch.py --project-root /pfad/zum/fachprojekt --issue 12 --check design
python3 scripts/factory_dispatch.py --project-root /pfad/zum/fachprojekt --issue 12 design
python3 scripts/factory_dispatch.py --project-root /pfad/zum/fachprojekt --issue 12 consult
```

`watch` startet neben dem Analysten auch den Designer bei einer neuen Freigabe; `scan` zeigt Designer-Kandidaten unter `design_candidates`. Der Bot-Dialog ist im lokalen `watch` nicht enthalten.

## GitHub Actions: Start ohne festen Arbeitsplatz

Für Fachprojekte mit GitHub als Quelle kann GitHub selbst den Analysten starten. Kein Rechner muss eingeschaltet bleiben. Die Initialisierung legt dafür `.github/workflows/re-analyst.yml` aus [templates/github-re-analyst.yml](templates/github-re-analyst.yml) an.

Ablauf eines Laufs:

1. Ein Mensch setzt `RE-Eingang`. GitHub startet den Workflow für genau dieses Issue. Andere Labels und Labels von Bots starten nichts.
2. Der Runner checkt das Fachrepo mit dem Bot-Token aus, damit der Analyst seinen Branch als Bot pushen kann.
3. Er holt die Factory im Stand, den `factory.md` bindet (Zeilen `Factory-Repository` und `Verwendeter Factory-Commit`). Ein Factory-Update ändert den Workflow deshalb nicht.
4. Er legt das Bot-Token als `.env.analyst` ab (Rechte 600, von Git ignoriert), setzt die Git-Identität des Bots und installiert die Engine aus `factory-source.json`.
5. `factory_dispatch.py … --issue <Nummer> run` prüft wie `watch`: letztes `RE-Eingang`-Ereignis von einem Menschen, `RE-Eingang` einzige Phase. Erst dann setzt er `RE-Analyse` und startet den Analysten.

Fortsetzung nach Antworten:

1. Ein Mensch kommentiert das Issue. Jede Zeile, die mit einer Fragen-ID beginnt (`F1.2: …`, `F1.2 - …` oder `F1.2 …`), ist eine Antwort; mehrere Antworten dürfen in einem Kommentar stehen. Ebenso zählt eine Anmerkung aus der [Klärungs-UI](klaerungs-ui.md) (Zeile `Anmerkung zu <Fundstelle>:`).
2. Der Workflow prüft mit `factory_dispatch.py … --check answer`: Issue in `RE-Analyse`, und seit dem letzten Beitrag des Bots gibt es mindestens eine Antwort von einem Menschen. Kommentare des Bots oder ohne Fragen-ID beenden den Lauf nach der Prüfung, ohne KI. In `RE-Umfang-zur-Sichtung` ist nichts mehr offen; dort gilt jeder menschliche Kommentar als Änderungswunsch, der Dispatcher setzt `RE-Analyse` und startet die Fortsetzung (Entscheidung RE, 23. Dezember 2026).
3. `factory_dispatch.py … --issue <Nummer> answer` startet die Fortsetzungsrunde auf dem Branch der vorigen Runde (`<engine>/re-feature-<Nummer>-…`). Das Phasenlabel bleibt `RE-Analyse`.
4. Mehrere Antworten kurz nacheinander starten mehrere Läufe nacheinander (`concurrency` je Issue). Der erste arbeitet alle ein; die folgenden finden nichts Neues und enden nach der Prüfung.

Grenze: GitHub hält je Issue nur einen wartenden Lauf. Kommt während eines laufenden Analystenlaufs erst eine Antwort und danach ein Bot-Kommentar, ersetzt dessen Lauf den wartenden. Deshalb liest der Analyst vor seinem letzten Beitrag die Kommentare erneut. Eine Antwort, die erst danach kommt, bitte nach Ende des Laufs noch einmal senden.

Designer und Bot-Dialog:

1. Ein Mensch setzt `RE-Umfang-bestaetigt`. Der Workflow prüft mit `--check design` und startet `design` (siehe [oben](#requirements-designer-nach-freigabe)).
2. In `RE-Design` startet jeder Kommentar den Workflow. `--check consult` lässt markierte Rückfragen und Antworten des Bots durch und außerdem jeden Kommentar eines Menschen: Das ist eine Rückmeldung des RE zur Ausarbeitung und startet eine Überarbeitungsrunde des Designers auf seinem Branch. Andere Bot-Kommentare enden nach der Prüfung ohne KI.
3. Kommentare des Bots lösen den Workflow aus, weil der Bot mit eigenem Token schreibt (nicht mit dem eingebauten `GITHUB_TOKEN`).
4. Die Ausarbeitung liegt in einem PR. Den legt der Dispatcher nach dem Start und nach jedem Designer-Lauf an oder findet den offenen wieder. Er bleibt bis zur Annahme ein Entwurf (Draft), damit ihn niemand vorzeitig merged; erst `accept` hebt den Entwurf auf und merged (Entscheidung RE, 24. Dezember 2026). Bietet der GitHub-Tarif keine Entwürfe, entsteht ein normaler PR (der Worker selbst hat keinen Zugriff auf PRs). Der Bot-Token braucht dafür das Recht Pull requests (Read and write).
5. Ist der RE einverstanden, setzt er `RE-Ausarbeitung-bestaetigt` (Entscheidung RE, 22. Dezember 2026). `--issue <Nummer> accept` legt den PR an, falls er fehlt, setzt die Phase `RE-Ausarbeitung-bestaetigt`, merged den PR und startet den Konzeptabgleich des Analysten (Modus `concept-sync`). Scheitert der Merge, steht das Issue wieder auf `RE-Design`. Damit ist die Ausarbeitung festgeschrieben. Setzt der RE das Label, während der Designer noch arbeitet, wartet die Annahme auf dessen Ende. Der Abschlusskommentar des Designers kann diesen wartenden Lauf verdrängen (siehe Grenze oben); dann holt der Lauf des Kommentars die Annahme nach. Sie gilt für den Stand, mit dem der Designer fertig geworden ist. Ein offener Änderungshinweis des Integrators wird vorher bearbeitet. Richtet er sich an den Designer, geht das Feature zurück auf `RE-Design`, und der RE nimmt danach neu an.
6. Merged der RE den PR selbst, gilt das ebenso. Das Merge-Ereignis (`pull_request` geschlossen und gemergt, Branch `<engine>/re-design-<Nummer>-…`) startet `factory_dispatch.py --branch <Branch> --event <Merge-Commit> merged`. Steht das Issue noch auf `RE-Design` (Merge von Hand), setzt der Dispatcher `RE-Ausarbeitung-bestaetigt`, und der Analyst gleicht das Konzept im Issue an die Entscheidungen des RE und die gemergten PBIs an und meldet in einem Kommentar, was er geändert hat. Ein Widerspruch ohne Entscheidung des RE wird zur Frage mit F-ID und setzt `RE-Analyse`.
7. Nach dem Konzeptabgleich kommen die Fachmodelle auf Main (Entscheidung RE, 26. Dezember 2026): Der Analyst führt Main und seinen Branch zusammen, der Dispatcher legt einen PR an und merged ihn selbst. Er tut das nur, wenn der Branch ausschließlich Fachmodelle und deren Fundstellen in `factory.md` ändert. Sonst, oder wenn der Merge scheitert, steht der Grund als Kommentar im Issue, und der nächste Konzeptabgleich holt den Stand nach.
8. Danach liest der [Junior Engineer](junior-review.md#automatischer-ablauf) das angenommene Feature. Schritte 5 bis 8 laufen in einem Workflow-Lauf; am Workflow ändert sich nichts. Hat der Analyst beim Abgleich eine Frage gestellt, entfallen Schritt 7 und 8 bis zur nächsten Annahme.

Unterschiede zu `watch`:

- Es gibt keinen Aktivierungszeitpunkt. Das Label-Ereignis selbst ist der Auslöser; ein vor der Einrichtung gesetztes Label startet erst, wenn es neu gesetzt wird, weil vorher kein Workflow lief.
- Das Laufjournal lebt nur während des Laufs. Schutz vor Doppelstarts geben das Phasenlabel (nach dem Start steht `RE-Analyse`) und die `concurrency`-Gruppe je Issue.
- Laufprotokolle werden nicht als Artefakt hochgeladen, weil sie in öffentlichen Repos für alle lesbar wären. Ergebnis und Fragen stehen im Issue, die Arbeit im Branch.
- Setzt ein Mensch `RE-Eingang` später erneut als einzige Phase, startet ein neuer Erstlauf. Das ist der bewusste Weg für einen Neustart.

### Integrator zwischen den Features

Der Integrator koordiniert Änderungen, die über ein Feature hinausgehen ([DEC-020](decisions/DEC-020-integrator-als-koordinator.md)). Er ändert selbst nichts, sondern beauftragt Analyst und Requirements Designer. Nach jedem Workerlauf prüft ein zweiter Job mit `--check integrate`, ob er gebraucht wird; ohne Anlass endet der Job ohne KI.

| Anlass | Woran der Dispatcher ihn erkennt |
| --- | --- |
| Feature-übergreifende Arbeit | Zeile `Betrifft auch: #<Nummer>` im Kommentar eines Workers, sobald das Feature in `RE-Design` oder `RE-Ausarbeitung-bestaetigt` steht |
| Nacharbeit abgeschlossen | Ein Hinweis des Integrators ist beantwortet und das Feature ist (wieder) angenommen |
| Mehrere fertige Features | Drei angenommene Features mit Arbeit nach dem letzten Vermerk des Integrators |

Ein Lauf betrachtet alles Wartende. Er folgt den genannten Features, den DEP-Abhängigkeiten sowie gemeinsamen Fachobjekten, Regeln und Rollen und lässt unabhängige Features aus. Arbeiten Analyst und Designer an einem Feature gerade noch, wartet es bis nach deren nächstem Lauf.

| Kommentar des Integrators (erste Zeile) | Wirkung |
| --- | --- |
| `Änderungshinweis des Integrators an den Analysten` | Startet den Analysten in diesem Issue |
| `Änderungshinweis des Integrators an den Requirements Designer` | Startet den Requirements Designer; ein angenommenes Feature geht zurück auf `RE-Design`, die Änderung kommt in einen neuen PR, und der RE nimmt sie erneut an |
| `Prüfvermerk des Integrators` | Hält fest, dass das Feature betrachtet wurde; startet nichts |

Jeder Punkt trägt eine ID (`I1.1`). Er gilt als offen, bis ein Worker mit einer Zeile antwortet, die mit dieser ID beginnt. Beispiel: Feature 5 benennt eine Rolle um, Feature 2 verwendet noch den alten Namen. Der Designer von 5 schreibt `Betrifft auch: #2`, der Integrator schreibt `I1.1: …` in Issue 2, der Designer von 2 passt die AK an und antwortet mit `I1.1: …`, und der RE nimmt Feature 2 erneut an.

Schutz vor Endlosschleifen: höchstens drei Runden je Feature ohne menschlichen Beitrag oder erneute Annahme. Ein Hinweis, den drei Kommentare der Worker nicht beantworten, startet nichts mehr. Eigene Kommentare des Integrators starten ihn nicht. In `RE-Analyse` und `RE-Umfang-zur-Sichtung` wirken nur Hinweise an den Analysten.

Bestehende Fachprojekte brauchen neben dem Factory-Update die neue Fassung von `.github/workflows/re-analyst.yml`; `update-factory` ändert diese Datei nicht.

Mit `watch` läuft der Integrator nicht; er setzt wie der Bot-Dialog GitHub Actions voraus.

### Einrichtung und Freigaben

Einmal je Fachrepo, durch eine Person mit Admin-Rechten:

| Schritt | Wo | Warum |
| --- | --- | --- |
| Actions erlauben | Org-Einstellungen → Actions → General und Repo-Einstellungen → Actions → General | Sonst startet kein Workflow. |
| Bot ist Mitglied mit Repo-Rolle Write | Repo-Einstellungen → Collaborators and teams | Push des Analysten-Branches, Labels und Kommentare. |
| Fine-grained Token des Bots, von der Org freigegeben | Bot-Konto → Developer settings; Org → Personal access tokens → Pending requests | Ohne Freigabe antwortet GitHub mit 403/404. Rechte: Contents, Issues, Pull requests jeweils Read and write. |
| Secret `FACTORY_GITHUB_ANALYST_TOKEN` | Repo-Einstellungen → Secrets and variables → Actions | Bot-Zugang im Lauf. GitHub verbietet Secret-Namen, die mit `GITHUB_` beginnen; deshalb das Präfix `FACTORY_`. Im Runner wird daraus wieder `GITHUB_ANALYST_TOKEN` in `.env.analyst`. |
| Secret für die Engine | ebenda | `ANTHROPIC_API_KEY` oder `CLAUDE_CODE_OAUTH_TOKEN` für Claude, `CODEX_API_KEY` für Codex. |
| Workflow-Datei auf dem Default-Branch | `.github/workflows/re-analyst.yml` | GitHub führt `issues`-Workflows nur vom Default-Branch aus. |

Labels, die der eingebaute `GITHUB_TOKEN` setzt, lösen keine weiteren Workflows aus; Labels vom Bot-Token schon. Für spätere Übergaben zwischen Workern setzt deshalb der Bot die Phasenlabels.

```mermaid
flowchart LR
  H["Mensch setzt RE-Eingang"] --> G["GitHub startet re-analyst.yml"]
  G --> C["Prüfung: menschliches Ereignis, einzige Phase"]
  C -->|ja| A["RE-Analyse setzen, Analyst (Claude oder Codex) startet"]
  C -->|nein| X["Lauf endet ohne Start"]
  A --> Q["Entwurf und Fragen im Issue, Arbeit im eigenen Branch"]
  F["Mensch setzt RE-Umfang-bestaetigt"] --> G
  C -->|Freigabe| D["RE-Design setzen, Freigabe festhalten, Requirements Designer startet"]
```

# Analystenstart über RE-Eingang

Bestätigtes Ziel vom 15. Dezember 2026: Ein menschlich gesetztes `RE-Eingang` startet die initiale Analystenarbeit automatisch. Weitere Phasenlabels pflegt der Analyst. Seit 18. Dezember 2026 (Entscheidung RE) startet jede menschliche Antwort mit Fragen-ID (Zeile beginnt mit `F<Runde>.<Nr>`, etwa `F1.2: …` oder `F1.2 - …`) automatisch die nächste Analystenrunde, solange das Issue in `RE-Analyse` steht. Seit 26. Dezember 2026 gilt das auch für den lokalen Starter `watch`. Seit 19. Dezember 2026 ([DEC-018](decisions/DEC-018-freigabe-label-als-designauftrag.md)) startet ein menschlich gesetztes `RE-Umfang-bestaetigt` den Requirements Designer, siehe [Requirements Designer nach Freigabe](#requirements-designer-nach-freigabe).

Für Fachprojekte mit Linear statt GitLab gilt derselbe Ablauf; Abweichungen in Zugang, Ereignisquelle und Aufruf stehen in [linear-anbindung.md](linear-anbindung.md).

## Lokaler Starter: ohne Server und ohne CI

[factory_dispatch.py](scripts/factory_dispatch.py) läuft mit `watch` auf dem Rechner eines RE und fragt die Quelle alle 30 Sekunden über ausgehendes HTTPS ab. Er startet dieselben Schritte wie GitHub Actions: Erstanalyse, Fortsetzung nach Antworten, Requirements Designer, Bot-Dialog, Annahme mit Merge, Konzeptabgleich, Junior Engineer, UI-Designer und auf Wunsch den Integrator. Gemeinsamer Stand ist immer die Quelle (zum Beispiel GitLab), auf dem Rechner läuft nur die KI.

```sh
python3 scripts/factory_dispatch.py --project-root /pfad/zum/fachprojekt watch
```

Beenden mit Strg+C. Der Starter arbeitet nur, solange das Fenster offen ist und der Rechner nicht schläft. Ein automatischer Start mit dem Rechner ist nicht enthalten.

### Mehrere REs arbeiten parallel

Jeder Starter bearbeitet nur Issues, deren erster Assignee „seine“ Person ist. Beispiel: Issue 12 ist Anna zugewiesen, Issue 15 Ben. Annas Rechner startet nur Worker für 12, Bens nur für 15.

| Frage | Antwort |
| --- | --- |
| Woher weiß der Starter, wer ich bin? | Aus deinem persönlichen Zugang der [Klärungs-UI](klaerungs-ui.md) (`.env.re`), sonst über `--assignee <Benutzername>`. |
| Was passiert mit nicht zugewiesenen Issues? | Nichts. Der Starter nennt sie einmal, damit sie nicht untergehen. |
| Kann ein Rechner alles bearbeiten? | Ja, mit `--assignee alle`. Dann darf für dieses Projekt kein zweiter Starter laufen. |
| Wer startet den Integrator? | Genau ein Rechner je Projekt, mit dem Zusatz `--integrator`. Er schaut über die Features aller REs. |
| Wie übernehme ich das Issue einer anderen Person? | Assignee umstellen, wenn auf dem anderen Rechner kein Worker mehr dafür läuft. War dort ein Lauf abgebrochen, das zuletzt vom RE gesetzte Label entfernen und als einziges RE-Label neu setzen. Nicht übertragene Arbeit bleibt auf dem ersten Rechner. |

Ein Rechner arbeitet seine Features nacheinander ab. GitHub Actions und `watch` nicht gleichzeitig für dasselbe Projekt nutzen: Beide würden dieselben Schritte starten.

### Nach einer Pause oder einem Abbruch

Der Starter liest den nächsten Schritt aus dem Zustand des Issues, nicht aus Ereignissen. Was geschah, während der Rechner aus war, holt er deshalb beim nächsten Start nach.

| Situation | Verhalten |
| --- | --- |
| Antwort, Freigabe oder Annahme bei ausgeschaltetem Rechner | Wird beim nächsten Start bearbeitet. |
| Label schon vor dem allerersten Start des Starters gesetzt | Kein Start; bewusst entfernen und neu setzen. |
| Starter beendet, Terminal geschlossen oder Rechner ausgefallen, während ein Worker lief | Der Lauf wird im selben Worktree fortgesetzt. Der Worker prüft zuerst, was schon erledigt ist. |
| Worker fehlgeschlagen (zum Beispiel Netz oder Kontingent) | Neuer Versuch nach 10 Minuten, höchstens drei. Ein Neustart des Starters gibt drei neue Versuche. Andere Features laufen weiter. |
| Merge der Ausarbeitung abgelehnt | Das Feature steht wieder auf `RE-Design`, der Grund steht als Kommentar im Issue. Danach `RE-Ausarbeitung-bestaetigt` neu setzen. |
| Merge des UI-Entwurfs abgelehnt | Ebenso, das Feature steht dann wieder auf `RE-UI-Design`. |
| Zwei RE-Phasenlabels zugleich | Kein geratener Übergang, außer ein RE-Label löst die vorige Phase ab (zum Beispiel `RE-Umfang-bestaetigt` neben `RE-Analyse`). |
| Vom Bot selbst gesetztes Startlabel | Kein Start. |

GitLab prüft einen Merge Request im Hintergrund, auch direkt nach dem Ende des Entwurfs. Der Starter wartet darauf bis zu fünf Minuten. Verlangt das Projekt eine Freigabe durch eine Person oder eine erfolgreiche Pipeline, nennt der Kommentar im Issue genau das.

Merged ein RE den Merge Request selbst statt über das Label, merkt der lokale Starter das nicht. Annahmen deshalb immer mit `RE-Ausarbeitung-bestaetigt` geben.

### Zugang und Ereignisprüfung

Der Projektbot wird mit dem vorhandenen [Analystenhelfer](.agents/skills/use-analyst/SKILL.md) geprüft. Tokenwerte bleiben in der ignorierten lokalen `.env.analyst`; keine persönliche Anmeldung als Ersatz. Die Git-Remote-Zuordnung muss zum freigegebenen HTTPS-Projekt passen. Git selbst nutzt den bereits zulässigen Repository-Zugang. Nach jeder erfolgreichen Runde überträgt der Starter den Branch des Workers, damit jeder Rechner dort weiterarbeiten kann.

Liegt der bereits eingerichtete Botzugang in einem getrennten Checkout desselben Projekts, wird dieser über `--credential-root` angegeben. Beide Remote-Zuordnungen werden geprüft. Die Geheimnisdatei wird nicht in neue Worktrees kopiert.

Die Triggerprüfung nutzt die von GitLab gelieferten [Labelereignisse](https://docs.gitlab.com/api/resource_label_events/) mit Aktion, Verfasser und Zeitpunkt; ein `updated_at` allein ist kein neuer Auftrag. Eine erneute Zustandsprüfung vor dem Prozessstart verringert Änderungen zwischen Erkennung und Ausführung; dies ist keine atomare GitLab-Sperre.

## Ausführung und Grenzen

Der Starter reserviert den Auftrag dauerhaft im gemeinsamen lokalen Git-Journal und erstellt einen eigenen `<engine>/re-feature-…`-Branch (`codex/…` oder `claude/…`, siehe [KI-Engine](#ki-engine-claude-codex-oder-mistral)) und Worktree vom frisch abgerufenen Main. Er startet einen neuen `codex exec`-Prozess mit begrenztem Analystenauftrag und festen [Rechten](#was-ein-codex-worker-darf). Die lokale Codex-Anmeldung und die erforderlichen Projektzugriffe müssen vorhanden sein. Der Analystenlauf startet weder Junior noch Requirements Designer.

Der Analyst liest Issue und Projektgrundlagen selbst über den erlaubten Botzugang, setzt bei Beginn `RE-Analyse` und pflegt andere Labels nur entsprechend den bestehenden Regeln. Ein Label zur Umfangsbestätigung erfordert den belegten menschlichen Bestätigungsstand. Kein Elternprozess leitet diese fachlichen Übergänge allein aus einem Exitcode ab. Ein Modellaufruf verursacht die reguläre Nutzung des vorhandenen Codex-Zugangs.

Beim automatischen Start setzt der Starter RE-Analyse über den aktuellen Bothelfer bereits nach erfolgreicher Prozesserzeugung und vor Übergabe des Analyseprompts. Scheitert der versionsgeprüfte Labelwechsel, wird der noch nicht beauftragte Prozess beendet und der Startfehler sichtbar gehalten. Der Analyst erhält dieselbe Pflegevorgabe für manuelle Starts. Der Phasenkatalog umfasst zusätzlich RE-Design während der Ausarbeitung durch den Requirements Designer und RE-QS beim Beginn der Integratorprüfung; diese beiden Labels starten selbst keine Rolle. Ein Eingangslabel neben einer dieser Phasen ist kein gültiger neuer Analystenauftrag.

Ausführung und Rückfragen erscheinen in der bestehenden Übersicht. Bei einer ordnungsgemäß gemeldeten Rückfrage bleibt der Lauf auch nach Ende des CLI-Prozesses als wartend erhalten. Der Starter schreibt weder Main noch bestehende Issue-Beschreibungen selbst um. Erhaltene Arbeit, Prozessprotokolle und Reservierungen bleiben im Fachprojekt. Die Übersicht zeigt zusätzlich Aktivität oder veraltete Aktivmeldung des Dispatchers, sobald dessen Laufzeit ebenfalls aktualisiert ist.

Eine lokale Prozesssperre lässt je Checkout nur einen Starter zu. Zwischen mehreren Rechnern trennt allein das Feld „Assignee“, siehe [Mehrere REs arbeiten parallel](#mehrere-res-arbeiten-parallel).

Die automatischen Starts sind eine zusätzliche Laufumgebung. Die kalte Junior-Prüfung bekommt davon nichts mit: Sie läuft in einem eigenen Prozess nur mit Feature-Beschreibung und PBIs. Bestehende Projektregeln, CI, Reviews und Git-Zuständigkeiten gelten auch für automatisch gestartete Analysten. Ein tatsächlicher Live-Durchlauf muss zusätzlich zu lokalen Tests geprüft werden; Mock-Prozesse belegen keine erfolgreiche Modellverarbeitung oder GitLab-Rückschreibung.

## Einrichtung durch die Projekt-Session

Die Session prüft Zugang, Projektzuordnung, gemeinsame Journalablage und lokale CLI. Sie stellt die geprüften Laufzeitdateien `factory_dispatch.py` und `factory_activity.py` sowie den benannten Bothelfer aus einem nachvollziehbaren Stand bereit. Produktwerte und Tokens gehören nicht in die Factory. Vor Aktivierung alte Eingangs-Issues sichtbar prüfen und nicht ungefragt starten.

Beispiel aus dem Methodencheckout, durch die Session mit den tatsächlichen Pfaden auszuführen:

```sh
python3 scripts/factory_dispatch.py --project-root /pfad/zum/fachprojekt --project-url https://gitlab.example.test/gruppe/projekt --analyst-helper /pfad/zum/analyst_gitlab.py init
python3 scripts/factory_dispatch.py --project-root /pfad/zum/fachprojekt --project-url https://gitlab.example.test/gruppe/projekt --analyst-helper /pfad/zum/analyst_gitlab.py scan
python3 scripts/factory_dispatch.py --project-root /pfad/zum/fachprojekt --project-url https://gitlab.example.test/gruppe/projekt --analyst-helper /pfad/zum/analyst_gitlab.py watch
```

`init` setzt den Anfangszeitpunkt einmalig und erhält ihn bei Wiederholung. `scan` zeigt Kandidaten, startet aber keinen Worker. `watch` ist der ausdrücklich aktivierte ausführende Dienst.

```mermaid
flowchart LR
  L["RE setzt Label oder kommentiert"] --> S["Lokaler Starter: Assignee, Phase und Dialog prüfen"]
  S --> W["Eigener Branch und Worktree; Worker startet"]
  W --> Q["Ergebnis oder Fragen im Feature-Issue"]
  Q --> L
```

Visualisierungsprüfung: Der Ablauf trennt automatischen Erststart und menschlich kontrollierte weitere Fragerunden. Die Worker-Timeline zeigt die tatsächliche Ausführung zusätzlich.


## KI-Engine: Claude, Codex oder Mistral

Welche KI den Analysten ausführt, legt jedes Fachprojekt in `factory-source.json` fest: `"engine": "claude"`, `"codex"` oder `"mistral"`. Fehlt der Eintrag, gilt `codex`, wie bei allen bisherigen Projekten. Die Initialisierung schreibt ihn mit `--engine claude`, `codex` oder `mistral`; `factory_dispatch.py --engine …` überschreibt ihn für einen einzelnen Aufruf. Alles, was sich zwischen den Engines unterscheidet, steht in [factory_engine.py](scripts/factory_engine.py).

| | Codex | Claude |
| --- | --- | --- |
| Aufruf | `codex exec` mit den Einstellungen aus [factory_engine.py](scripts/factory_engine.py) (`codex_access`) | `claude -p --output-format stream-json --verbose --permission-mode acceptEdits --allowedTools "Bash(python3:*)" "Bash(git:*)" --add-dir <factory>` |
| Rechte | Codex-Sandbox mit eigenem Rechteprofil, siehe [Was ein Codex-Worker darf](#was-ein-codex-worker-darf) | Dateiänderungen im Worktree; Shell nur für Bothelfer (`python3`) und `git`; alles andere wird abgelehnt, weil niemand zustimmen kann |
| Anmeldung lokal | vorhandene Codex-Anmeldung | vorhandene Claude-Code-Anmeldung |
| Anmeldung in GitHub Actions | Secret `CODEX_API_KEY` | Secret `ANTHROPIC_API_KEY` (nach Verbrauch abgerechnet) oder `CLAUDE_CODE_OAUTH_TOKEN` aus `claude setup-token` (über das eigene Abo) |
| Branch | `codex/re-feature-…` | `claude/re-feature-…` |

Prompt und Regeln sind für alle gleich; Mistral steht [unten](#mistral). Der Prompt nennt den Pfad zur Anleitung von `use-analyst`, damit keine Engine einen installierten Skill braucht.

### Mistral

Mistral läuft über das Kommandozeilenprogramm Mistral Vibe (`pipx install mistral-vibe==3.2.9`). Zwischen Factory und Vibe steht [factory_vibe.py](scripts/factory_vibe.py): Es legt die Einstellungen in einem eigenen Ordner an (`~/.requirement-factory/vibe`, die persönliche `~/.vibe` bleibt unberührt) und meldet den Verbrauch so wie Claude Code.

| Bereich | Regel |
| --- | --- |
| Anmeldung | Umgebungsvariable `MISTRAL_API_KEY`, in GitHub Actions das Secret gleichen Namens |
| Worker | Dateien lesen und ändern im Worktree; Shell für `python3`, `git` und zum Nachsehen (`ls`, `cat`, `grep`, `head`, `wc`, `find`) |
| Chat | Nur lesen und suchen |
| Junior | Keine Werkzeuge |
| Immer aus | Websuche, MCP, Connectors, Telemetrie, automatische Updates |

- **Das Netz ist nicht begrenzt** wie bei Codex. Wie bei Claude schützt nur die kurze Liste erlaubter Befehle, und `python3` kann selbst ins Netz.
- **Vibe fragt beim Start bei `chat.mistral.ai`** nach Vorgaben deiner Mistral-Organisation. Projektinhalte gehen dabei nicht mit.
- **Ein Ordner `.vibe` im Fachprojekt** stoppt den Worker, weil er dessen Rechte erweitern könnte.

Geprüft am 28. Dezember 2026 mit Vibe 3.2.9 unter Linux und einem simulierten Modell, noch nicht mit einem echten Mistral-Schlüssel und nicht unter macOS.

### Was ein Codex-Worker darf

Ohne eigene Einstellungen hat ein Codex-Worker kein Netz und darf nicht committen. Der Starter gibt ihm deshalb bei jedem Aufruf ein eigenes Rechteprofil mit. Die persönliche Codex-Konfiguration bleibt unverändert.

| Bereich | Regel |
| --- | --- |
| Dateien | Schreiben nur im eigenen Worktree, im `.git`-Ordner des Fachprojekts und in temporären Ordnern. Git-Hooks und Git-Konfiguration bleiben gesperrt, weil sie später Programme außerhalb der Sandbox starten könnten. |
| Netz | Nur der Server der Quelle und des Git-Repositorys, zum Beispiel `gitlab.example.org`. Keine Websuche. So gelangen Kundeninformationen nicht an andere Server. |
| Rückfragen nach mehr Rechten | Keine (`approval_policy="never"`). Was nicht erlaubt ist, scheitert. |
| Pushen | Klappt die Git-Anmeldung in der Sandbox nicht, committet der Worker nur. Der Starter überträgt den Branch. |

Das Modell selbst läuft bei OpenAI und bekommt alles, was der Worker liest. Das Profil begrenzt nur, wohin die Befehle des Workers sonst noch gelangen. Nicht begrenzt sind MCP-Anbindungen aus der persönlichen Codex-Konfiguration; siehe [azure-devops.md](azure-devops.md#mcp-nur-in-der-eigenen-sitzung).

Geprüft am 27. Dezember 2026 mit Codex 0.180.0 unter Linux und einem simulierten Modell. Unter macOS nutzt Codex eine andere Sandbox-Technik; dort zeigt der Prüfbefehl, ob es klappt.

### Einrichtung prüfen

Im Ordner des Fachprojekts ausführen. Der Prüfbefehl startet keine KI und ändert in der Quelle nichts:

```sh
python3 ../requirement-factory/scripts/factory_check.py
```

Mit `--mit-ki` bekommt danach jedes verwendete Codex-Modell einen winzigen Auftrag mit den Rechten eines Workers. So zeigt sich, ob das Konto die Modelle verwenden darf.

Er prüft Python, Projektzuordnung, Git, KI-Anmeldung, Projektbot samt Merge-Recht, Phasenlabels, den persönlichen Zugang und die Grenzen der Worker. Jede Zeile mit `FEHLT` sagt, was zu tun ist.

## Welches Modell ein Worker bekommt

Die Zuordnung steht in [models.json](models.json), nicht im Code: Jede Aufgabe hat eine Stufe (`simple`, `standard`, `hard`), jede Stufe je Anbieter ein Modell, den Denkaufwand und ein Ersatzmodell. Keine KI wählt das Modell; die Aufgabe sagt schon, wie schwer sie ist. `hard` haben nur die erste Ausarbeitung und der Integrator.

Ein Fachprojekt kann einzelne Angaben mit einer Datei `factory-models.json` neben `factory-source.json` ändern, zum Beispiel:

```json
{
  "providers": ["claude", "mistral"],
  "tasks": {"junior": {"provider": "mistral", "level": "simple"}}
}
```

Hier arbeitet das Projekt mit Claude, nur der Junior läuft bei Mistral. `providers` nennt alle Anbieter, die Inhalte dieses Projekts bekommen dürfen. Ohne diese Angabe ist nur der Anbieter aus `factory-source.json` erlaubt, damit nichts versehentlich woanders landet. Die Factory wechselt nie von selbst den Anbieter. Branches heißen weiter nach dem Anbieter des Projekts.

| Stufe | Claude | Codex | Mistral |
| --- | --- | --- | --- |
| `simple` | Haiku 5.5 | GPT-6 Luna | Small 4 |
| `standard` | Sonnet 5.6 | GPT-6.2 Sol | Large 4 |
| `hard` | Opus 5.6 | GPT-6.2 Sol, mehr Denkaufwand | Large 4, mehr Denkaufwand |

Ist ein Ersatz nötig, weicht Claude Code selbst aus. Codex startet der Dispatcher einmal mit dem Ersatzmodell neu, aber nur, wenn der Worker noch nichts getan hat. Mistral hat kein Ersatzmodell.

### Modelltabelle pflegen

Rhythmus: **einmal je Quartal**, außerdem bei einem neuen Modell oder einer Preisänderung.

1. Verbrauch ansehen (`factory_usage.py`, siehe unten) und mit den Ergebnissen der Worker vergleichen.
2. Modelle, Ersatzmodelle und Preise bei den Anbietern prüfen.
3. `models.json` ändern und `reviewed` auf das Datum der Prüfung setzen, auch wenn sich sonst nichts ändert.
4. Als Pull Request vorlegen; der RE gibt ihn frei. Fachprojekte bekommen den Stand mit dem nächsten Factory-Update.

Ist die letzte Prüfung älter als `review_after_days`, erinnern Dispatcher, Prüfbefehl und `factory_usage.py` daran.

## Verbrauch je Lauf

Der Dispatcher hält nach jedem Workerlauf fest, was er verbraucht hat: Rolle, Aufgabe, Feature, Modell, Tokens, Kosten, Dauer und ob der Lauf gelang. Die Zeile steht im Protokoll und bei GitHub Actions zusätzlich in der Zusammenfassung des Laufs.

Dauerhaft liegt sie als eine kleine JSON-Datei je Lauf auf dem Branch `factory/verbrauch` des Fachprojekts. Der Branch berührt weder Main noch die Issues und startet keinen Worker. Er wird nie gemergt. Scheitert das Festhalten, läuft der Worker trotzdem normal weiter.

Ansehen, im Ordner des Fachprojekts:

```sh
python3 ../requirement-factory/scripts/factory_usage.py              # eine Zeile je Feature
python3 ../requirement-factory/scripts/factory_usage.py --feature 13 # jeder Lauf zu Feature 13
```

Die Klärungs-UI zeigt die Summe unter dem Titel des Features.

- **Kosten** sind eine Schätzung, keine Rechnung. Bei einem Abo sind es reine Rechenwerte. Claude meldet sie selbst; für Codex und Mistral rechnet die Factory mit den Preisen der Modelltabelle.
- **Läufe des Integrators** über mehrere Features werden nicht aufgeteilt, sondern getrennt summiert.
- **Nicht erfasst** ist der übergreifende Chat der Klärungs-UI.

## Requirements Designer nach Freigabe

Entscheidung vom 19. Dezember 2026, siehe [DEC-018](decisions/DEC-018-freigabe-label-als-designauftrag.md). Setzt ein Mensch `RE-Umfang-bestaetigt`, startet der Requirements Designer. Neben dem Freigabe-Label dürfen noch `RE-Analyse` oder `RE-Umfang-zur-Sichtung` stehen; andere RE-Phasen verhindern den Start.

| Ereignis | Verhalten |
| --- | --- |
| Mensch setzt `RE-Umfang-bestaetigt` | Starter legt Branch `<engine>/re-design-<Nummer>-<Ereignis>` an (oder setzt den Branch einer früheren Freigabe fort), committet `freigaben/feature-<Nummer>-<Ereignis>.md` mit Beschreibung, Issue-Version und Main-Commit, setzt `RE-Design` und startet den Designer. |
| Bot setzt `RE-Umfang-bestaetigt` | Kein Start. |
| Dieselbe Freigabe noch einmal geprüft | Kein zweiter Lauf (Reservierung je Freigabe-Ereignis, im GitHub-Actions-Weg die Phase `RE-Design`). |
| Erneute Freigabe nach Rückgabe in die Analyse | Neuer Lauf auf dem bisherigen Designer-Branch, mit neuer Freigabedatei. |

Bot-Dialog in `RE-Design`:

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

`scan` zeigt Designer-Kandidaten unter `design_candidates`.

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
8. Danach liest der [Junior Engineer](junior-review.md#automatischer-ablauf) das angenommene Feature. Schritte 5 bis 9 laufen in einem Workflow-Lauf. Hat der Analyst beim Abgleich eine Frage gestellt, entfallen Schritt 7 bis 9 bis zur nächsten Annahme.
9. Zuletzt beginnt der [UI-Designer](#ui-designer-nach-der-annahme), wenn die Ausarbeitung ein UI verlangt.

### UI-Designer nach der Annahme

Ausgangspunkt ist die Zeile „UI: …“ in der README der angenommenen PBIs ([DEC-021](decisions/DEC-021-ui-designer-startet-nach-annahme.md)). Der Starter liest sie auf Main und beginnt nur bei „UI: nötig“ und nur, wenn kein angenommener Entwurf auf dem Stand dieser PBIs beruht.

| Ereignis | Was der Dispatcher tut |
| --- | --- |
| Ausarbeitung angenommen, UI nötig | Setzt `RE-UI-Design` und startet den UI-Designer auf dem Branch `<engine>/re-ui-<Nummer>-…` mit eigenem PR (`ui-design`). |
| Kommentar des RE in `RE-UI-Design` | Startet die Überarbeitung (`ui-review`). |
| `RE-Ausarbeitung-bestaetigt`, es gibt nur Ablauf und Skizzen | Startet den UI-Designer für den Prototyp (`ui-review`). |
| `RE-Ausarbeitung-bestaetigt`, der Prototyp liegt vor | Merged den Entwurf, wenn der Branch nur Dateien unter `ui-design/` ändert, und vermerkt „UI-Entwurf angenommen“. |
| Der angenommene Entwurf enthält `folgen.md` | Startet den Requirements Designer (`design-ui`); das Feature steht wieder auf `RE-Design`, und der RE nimmt es erneut an. |

Beispiel: Der Prototyp zeigt, dass ein Datum auch ohne Punkte getippt werden darf. Das AK verlangt Punkte. Der UI-Designer schreibt die Abweichung in `folgen.md` und nennt sie im Kommentar. Mit der Annahme gilt sie als entschieden, und der Requirements Designer ändert das AK.

Eine Annahme, die der RE vor dem neuesten Stand des Entwurfs gesetzt hat, zählt nicht für diesen Stand: Das Feature bleibt in `RE-UI-Design`, und ein Kommentar erklärt es.

Ältere Ausarbeitungen haben keine UI-Zeile, bei ihnen startet nichts. Soll es doch ein UI geben, `RE-Design` setzen und das als Kommentar schreiben.

Bestehende Fachprojekte brauchen neben dem Factory-Update die neue Fassung von `.github/workflows/re-analyst.yml`, sonst starten Kommentare in `RE-UI-Design` nichts. Das neue Label entsteht mit dem Befehl `labels` des Bothelfers; auf GitHub und GitLab sonst beim ersten Setzen.

Unterschiede zu `watch`:

- Es gibt keinen Aktivierungszeitpunkt. Das Label-Ereignis selbst ist der Auslöser; ein vor der Einrichtung gesetztes Label startet erst, wenn es neu gesetzt wird, weil vorher kein Workflow lief.
- Das Laufjournal lebt nur während des Laufs. Schutz vor Doppelstarts geben das Phasenlabel (nach dem Start steht `RE-Analyse`) und die `concurrency`-Gruppe je Issue.
- Laufprotokolle werden nicht als Artefakt hochgeladen, weil sie in öffentlichen Repos für alle lesbar wären. Ergebnis und Fragen stehen im Issue, die Arbeit im Branch.
- Setzt ein Mensch `RE-Eingang` später erneut als einzige Phase, startet ein neuer Erstlauf. Das ist der bewusste Weg für einen Neustart.

### Integrator zwischen den Features

Der Integrator koordiniert Änderungen, die über ein Feature hinausgehen ([DEC-020](decisions/DEC-020-integrator-als-koordinator.md)). Er ändert selbst nichts, sondern beauftragt Analyst und Requirements Designer. Nach jedem Workerlauf prüft ein zweiter Job mit `--check integrate`, ob er gebraucht wird; ohne Anlass endet der Job ohne KI.

| Anlass | Woran der Dispatcher ihn erkennt |
| --- | --- |
| Feature-übergreifende Arbeit | Zeile `Betrifft auch: #<Nummer>` im Kommentar eines Workers, sobald das Feature in `RE-Design`, `RE-UI-Design` oder `RE-Ausarbeitung-bestaetigt` steht |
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

Mit `watch` startet ihn genau ein Rechner je Projekt, siehe [Mehrere REs arbeiten parallel](#mehrere-res-arbeiten-parallel).

### Einrichtung und Freigaben

Einmal je Fachrepo, durch eine Person mit Admin-Rechten:

| Schritt | Wo | Warum |
| --- | --- | --- |
| Actions erlauben | Org-Einstellungen → Actions → General und Repo-Einstellungen → Actions → General | Sonst startet kein Workflow. |
| Bot ist Mitglied mit Repo-Rolle Write | Repo-Einstellungen → Collaborators and teams | Push des Analysten-Branches, Labels und Kommentare. |
| Fine-grained Token des Bots, von der Org freigegeben | Bot-Konto → Developer settings; Org → Personal access tokens → Pending requests | Ohne Freigabe antwortet GitHub mit 403/404. Rechte: Contents, Issues, Pull requests jeweils Read and write. |
| Secret `FACTORY_GITHUB_ANALYST_TOKEN` | Repo-Einstellungen → Secrets and variables → Actions | Bot-Zugang im Lauf. GitHub verbietet Secret-Namen, die mit `GITHUB_` beginnen; deshalb das Präfix `FACTORY_`. Im Runner wird daraus wieder `GITHUB_ANALYST_TOKEN` in `.env.analyst`. |
| Secret für die Engine | ebenda | `ANTHROPIC_API_KEY` oder `CLAUDE_CODE_OAUTH_TOKEN` für Claude, `CODEX_API_KEY` für Codex, `MISTRAL_API_KEY` für Mistral. |
| Workflow-Datei auf dem Default-Branch | `.github/workflows/re-analyst.yml` | GitHub führt `issues`-Workflows nur vom Default-Branch aus. |

Labels, die der eingebaute `GITHUB_TOKEN` setzt, lösen keine weiteren Workflows aus; Labels vom Bot-Token schon. Für spätere Übergaben zwischen Workern setzt deshalb der Bot die Phasenlabels.

```mermaid
flowchart LR
  H["Mensch setzt RE-Eingang"] --> G["GitHub startet re-analyst.yml"]
  G --> C["Prüfung: menschliches Ereignis, einzige Phase"]
  C -->|ja| A["RE-Analyse setzen, Analyst (Claude, Codex oder Mistral) startet"]
  C -->|nein| X["Lauf endet ohne Start"]
  A --> Q["Entwurf und Fragen im Issue, Arbeit im eigenen Branch"]
  F["Mensch setzt RE-Umfang-bestaetigt"] --> G
  C -->|Freigabe| D["RE-Design setzen, Freigabe festhalten, Requirements Designer startet"]
```

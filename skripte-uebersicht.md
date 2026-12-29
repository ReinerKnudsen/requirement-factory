# Welches Skript macht was?

Diese Seite ist die Landkarte zu den Python-Skripten der Factory. Die Einzelheiten stehen in den Skripten selbst: Jede Datei beginnt mit einer Beschreibung, jede Funktion erklärt ihren Zweck, ihre Eingaben und ihr Ergebnis.

## Die Idee in fünf Sätzen

1. Ein Mensch setzt im Issue ein Label oder schreibt einen Kommentar.
2. Der Dispatcher liest daraus, welcher Worker als Nächstes dran ist.
3. Er baut den Auftrag (Prompt) und startet eine KI in einem eigenen Arbeitsordner.
4. Die KI liest und schreibt im Issue nur über den Bothelfer.
5. Danach hält die Factory Ergebnis und Verbrauch fest und wartet auf das nächste Ereignis.

**Keines der Skripte trifft fachliche Entscheidungen.** Sie organisieren nur, wer wann mit welchem Material arbeitet.

## Skripte, die du selbst startest

Fast alle liegen in `scripts/`. Mit `--help` erklärt sich jedes davon selbst, ausgenommen `export_playbook_pdf.py`, das dafür erst seine Zusatzprogramme braucht.

| Skript | Wofür |
| --- | --- |
| `factory_check.py` | Prüft, ob auf diesem Rechner alles für den Dauerbetrieb bereit ist, und nennt, was fehlt. Mit `--mit-ki` arbeitet zusätzlich jedes Codex-Modell einmal kurz |
| `factory_dispatch.py` | Startet Worker: im Dauerbetrieb mit `watch` oder einmalig für ein Issue (so ruft es GitHub Actions auf) |
| `factory_klaerung.py` | Öffnet die Klärungs-UI im Browser, in der du Fragen beantwortest |
| `factory_activity.py` | Zeigt mit `list` oder `serve`, was die Worker getan haben |
| `factory_usage.py` | Zeigt Tokens und Kosten je Feature |
| `factory_devops.py` | Gibt fertige PBIs zum Kopieren nach Azure DevOps aus und übernimmt Features von dort |
| `install_factory_skills.py` | Installiert die Skills der Factory für Claude, Codex oder Mistral |
| `live_test.py` | Probiert den Zugriff auf GitHub, GitLab oder Linear Schritt für Schritt aus, ohne KI |
| `export_playbook_pdf.py` | Erzeugt aus dem Playbook ein PDF für das reMarkable |

Zwei weitere Skripte startet normalerweise der Skill `initialize-factory` für dich. Sie liegen in `.agents/skills/initialize-factory/scripts/`:

| Skript | Wofür |
| --- | --- |
| `initialize_project.py` | Bindet ein Fachprojekt an die Factory an |
| `update_project.py` | Hebt ein angebundenes Fachprojekt auf eine neuere Factory-Version |

## Bausteine, die von anderen Skripten benutzt werden

Diese Dateien startest du normalerweise nicht selbst.

**Rund um den Dispatcher** (`scripts/`)

| Skript | Wofür | Benutzt von |
| --- | --- | --- |
| `factory_watch.py` | Die Schleife des Dauerbetriebs: Issues ansehen, Schritt ausführen, Abgebrochenes fortsetzen | Dispatcher |
| `factory_engine.py` | Baut den Startbefehl für Claude, Codex oder Mistral und legt fest, was die KI darf | Dispatcher, Klärungs-UI, Prüfung |
| `factory_vibe.py` | Hülle um Mistral Vibe, damit es sich wie die anderen KIs verhält | wird statt `vibe` gestartet |
| `factory_models.py` | Wählt je Aufgabe das Modell aus `models.json` | Dispatcher, Klärungs-UI, Prüfung, Verbrauch |
| `factory_dialog.py` | Erkennt in den Kommentaren, welcher Worker mit wem spricht | Dispatcher und alle Rollen |
| `factory_integrator.py` | Rolle Integrator: Wann läuft er, was ist sein Auftrag? | Dispatcher |
| `factory_junior.py` | Rolle Junior Engineer: Wann läuft er, was bekommt er zu lesen? | Dispatcher, UI-Designer |
| `factory_ui.py` | Rolle UI-Designer: Wann läuft er, was ist sein Auftrag? | Dispatcher |
| `factory_ui_check.py` | Zeigt einen UI-Entwurf in einem echten Browser und meldet Skriptfehler | UI-Designer während seines Laufs |

Die Aufträge für Analyst und Requirements Designer stehen direkt in `factory_dispatch.py` (Funktionen, die auf `_prompt` enden).

**Zugriff auf die Issues** (`.agents/skills/use-analyst/scripts/`)

| Skript | Wofür |
| --- | --- |
| `analyst_source.py` | Der Bothelfer: der einzige Weg, auf dem Worker Issues lesen und schreiben |
| `analyst_github.py`, `analyst_gitlab.py`, `analyst_linear.py` | Ältere Einstiege für Fachprojekte, die noch an eine frühere Factory-Version gebunden sind |
| `factory_source/cli.py` | Die Befehle des Bothelfers, zum Beispiel `show`, `dialog` und `comment` |
| `factory_source/registry.py` | Sucht zur Quelle den passenden Connector und stellt die Verbindung her |
| `factory_source/config.py` | Liest `factory-source.json` |
| `factory_source/base.py` | Beschreibt, was jeder Connector können muss |
| `factory_source/github.py`, `gitlab.py`, `linear.py` | Die drei Connectoren |
| `factory_source/model.py` | Gemeinsame Begriffe wie `Feature` und `Contribution` (Kommentar) |
| `factory_source/ticket.py` | Aufbau der Issue-Beschreibung |
| `factory_source/common.py` | Phasenlabels, Zugangsdaten und Fehlerklassen |

**Klärungs-UI** (`scripts/klaerung/`)

| Skript | Wofür |
| --- | --- |
| `server.py` | Nimmt die Anfragen des Browsers an |
| `access.py` | Trägt alles zu einem Feature zusammen und schreibt deine Antworten |
| `dialog.py` | Erkennt Fragen und Annahmen und ob sie noch offen sind |
| `phases.py` | Weiß, welches Label du als Nächstes setzen darfst |
| `pbis.py` | Liest PBIs, Fachmodelle und UI-Entwürfe aus Git |
| `entries.py` | Findet heraus, wofür eine Kennung wie R-07 steht |
| `chat.py` | Beantwortet Fragen über alle Features hinweg |

**Austausch mit Azure DevOps** (`scripts/devops/`)

| Skript | Wofür |
| --- | --- |
| `export.py` | Sammelt die angenommenen PBIs und zerlegt sie in Felder |
| `wording.py` | Ersetzt interne IDs durch lesbare Namen |
| `page.py` | Baut die Seite mit den Kopierknöpfen |
| `intake.py` | Legt aus einem Azure-DevOps-Feature ein Issue an |

Die Dateien `__init__.py` machen einen Ordner zu einem Python-Paket.

## Beispiel: Was passiert nach dem Label RE-Eingang?

Der Dauerbetrieb läuft, und jemand setzt an Issue #12 das Label `RE-Eingang`. Du kannst jeden Schritt in der genannten Funktion nachlesen:

1. `factory_watch.py`, `Starter.round`: Die Schleife holt alle offenen Issues und findet #12.
2. `factory_dispatch.py`, `step_due`: Das Label bedeutet „Analyse ist dran“.
3. `factory_dispatch.py`, `launch`: Der Lauf wird angemeldet und bekommt einen eigenen Branch und Arbeitsordner.
4. `factory_dispatch.py`, `analyst_prompt`: Der Auftrag für den Analysten entsteht.
5. `factory_models.py`, `choose`: Für die Aufgabe „analyse“ wird das Modell gewählt.
6. `factory_dispatch.py`, `run_worker`: Die KI startet mit dem Befehl aus `factory_engine.py`, `command`.
7. `analyst_source.py`: Darüber liest die KI das Issue und stellt ihre Fragen als Kommentar.
8. `factory_usage.py`, `report`: Tokens und Kosten werden festgehalten.

Beantwortest du danach die Fragen, beginnt es wieder bei Schritt 1, diesmal mit der Aufgabe „answer“.

## Empfohlene Reihenfolge zum Lesen

1. `scripts/klaerung/phases.py`: sehr kurz, gut zum Eingewöhnen
2. `scripts/factory_models.py`: überschaubar, ohne Git und Netz
3. `scripts/factory_watch.py`: die Schleife, die alles antreibt
4. `scripts/factory_dispatch.py`: das größte Skript. Lies zuerst die Beschreibung am Anfang, dann `step_due` und `launch`; die nummerierten Kommentare in `launch` führen durch einen Lauf.
5. `.agents/skills/use-analyst/scripts/factory_source/base.py`, danach `github.py`: der Zugriff auf Issues

## So liest du die Beschreibung einer Funktion

Alle Funktionen verwenden Docstrings im Google-Stil. Ein Beispiel aus `factory_watch.py`:

```python
def must_wait(step):
    """Prüft, ob ein gescheiterter Schritt noch bis zum nächsten Versuch warten muss.

    Args:
        step (dict): Eintrag aus dem Journal.

    Returns:
        bool: True während der Wartezeit RETRY_AFTER.
    """
```

- Die **erste Zeile** sagt, was die Funktion tut.
- **Args** nennt jede Eingabe mit Typ und Bedeutung.
- **Returns** nennt Typ und Bedeutung des Ergebnisses. Fehlt der Abschnitt, gibt die Funktion nichts Nennenswertes zurück.
- **Raises** nennt Fehler, mit denen man rechnen muss.
- **Yields** steht statt Returns, wenn eine Funktion mehrere Werte nacheinander liefert.

In VS Code erscheint dieser Text, wenn du mit der Maus auf einen Funktionsnamen zeigst.

## Tests

Die Tests liegen in `tests/` und heißen meist wie das Skript, das sie prüfen: `test_factory_watch.py` prüft `factory_watch.py`. Bei diesen verrät der Name es nicht:

| Test | Prüft |
| --- | --- |
| `test_analyst_access.py`, `test_analyst_linear.py` | Bothelfer für GitLab und Linear |
| `test_factory_source.py` | Den Ordner `factory_source/`, vor allem GitHub |
| `test_factory_initialization.py`, `test_factory_update.py` | `initialize_project.py` und `update_project.py` |
| `test_klaerung.py` | Den Ordner `klaerung/` |
| `test_project_overview.py` | Die Projektübersicht in `factory_activity.py` |
| `test_skill_installation.py` | `install_factory_skills.py` |

## Regeln für neue Skripte

- Die Datei beginnt mit einer Beschreibung: Was macht sie, wer benutzt sie, wenn möglich ein Beispiel.
- Jede Funktion bekommt einen Docstring im Google-Stil auf Deutsch, auch kleine Hilfsfunktionen.
- Kommentare im Code erklären das Warum, nicht noch einmal das Was.
- Ein neues Skript bekommt hier eine Zeile.

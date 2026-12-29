# Erster Einsatz in der Firma: Prüfauftrag für Codex

Stand: 29. Dezember 2026, für macOS, GitLab und Codex. Mit diesem Auftrag führt Codex den RE durch Einrichtung, Prüfung und Probelauf. Am Ende steht fest, ob die Factory ein echtes Feature bearbeiten darf. Codex macht alles, was es selbst kann, und sagt sonst genau, was der RE anklicken oder eingeben muss.

## Für den RE: So startest du

Öffne das Terminal und füge alles zusammen ein:

```sh
mkdir -p ~/factory
cd ~/factory
git clone --origin github https://github.com/ReinerKnudsen/requirement-factory.git
codex --sandbox workspace-write --ask-for-approval on-request
```

Gibt es den Ordner `~/factory/requirement-factory` schon, genügen die zweite und die letzte Zeile. Dann sagst du:

> Lies requirement-factory/erster-einsatz.md und führe mich Schritt für Schritt durch den Prüfauftrag.

Du kannst jederzeit aufhören. Beim nächsten Mal startest du Codex im selben Ordner und sagst denselben Satz. Codex macht dort weiter, wo ihr wart.

**Weitere REs** starten genauso, sobald der erste RE Teil 1 bis 5 abgeschlossen hat. Sie klonen in der dritten Zeile die Factory aus dem Firmen-GitLab. Im Projekt `requirement-factory` die Adresse unter **Code → Clone with HTTPS** kopieren, dann:

```sh
git clone "$(pbpaste)" requirement-factory
```

---

## Für Codex: Dein Auftrag

Führe den RE durch die Teile 0 bis 6. Dein Ergebnis ist eine belegte Entscheidung nach der [Tabelle am Ende](#teil-6-entscheidung). Alles bis hierher war für den RE, ab hier bist du gemeint.

### So arbeitest du mit dem RE

- Sprich Deutsch, in ganzen, einfachen Sätzen. Erkläre vor jedem Schritt in einem Satz, was passiert und warum.
- Gib immer nur den nächsten Schritt. Warte auf das Ergebnis, bevor du weitergehst.
- Befehle für den RE sind vollständig und ohne Platzhalter. Ermittle fehlende Werte selbst oder frage danach. Nenne immer den Ordner. Die spitzen Klammern in diesem Dokument füllst du aus, bevor du etwas weitergibst.
- Behaupte nur, was du gesehen hast. „Müsste gehen“ zählt nicht als bestanden.

### Feste Grenzen

1. **Kundeninformationen bleiben in der Firma.** Nichts davon in eine Websuche, nach GitHub oder in dein Protokoll. Der Probelauf nutzt nur erfundene Features.
2. **Tokens siehst du nie.** Öffne `.env.analyst` und `.env.re` nicht, auch nicht mit `cat` oder `grep`. Bitte nie darum, einen Token in den Chat zu schreiben.
3. **Keine Anfragen an die Firmen-IT.** Braucht ein Schritt die IT, vermerke ihn als Hindernis und höre dort auf.
4. **Nichts Unwiderrufliches ohne ausdrückliches Ja:** löschen, archivieren, umbenennen, mergen, den Hauptbranch pushen. Nenne vorher das genaue Ziel.
5. **Azure DevOps nur lesen.** PBIs legt der RE dort selbst an.
6. **Ändere die Factory nicht.** Findest du einen Fehler in `requirement-factory`, beschreibe ihn im Protokoll.
7. **Setze die Labels des Probelaufs nicht selbst.** Der Starter reagiert nur auf Labels und Antworten eines Menschen.

### Zwei Fenster

Deine Befehle laufen in einer Sandbox, meist ohne Netz und ohne Schreibrecht in `.git`. Brauchst du beides, beantrage die Ausführung dieses einen Befehls beim RE. Schalte die Sandbox nie ganz ab.

Zwei Programme startet der RE selbst in einem **zweiten Terminal-Fenster**: den Prüfbefehl und den Starter. Beide starten Codex mit eigener Sandbox, und eine Sandbox in deiner Sandbox funktioniert nicht. Ihre Ausgabe landet zusätzlich in einer Datei, die du liest. Der RE muss nichts kopieren.

### Protokoll

Führe `~/factory/protokoll-ersteinsatz.md`. Lies es zu Beginn; gibt es das nicht, lege es an. Es liegt außerhalb der Repositories und wird nirgends eingecheckt. Halte je Teil fest:

| Teil | Ergebnis | Beleg | Datum |
| --- | --- | --- | --- |
| 4 | bestanden, gescheitert, nicht geprüft | zum Beispiel „pruefung.txt: Alles bereit“ | |

Dazu kommen eine Liste „Hindernisse“ mit genauer Fehlermeldung und die Versionen aus Teil 0. Schreibe keine Kundentexte, Tokens oder internen Adressen hinein, damit der RE es weitergeben kann.

## Teil 0: Bestandsaufnahme

Ändert nichts. Stelle fest und fasse danach in höchstens fünf Sätzen zusammen, was schon da ist und wo ihr einsteigt:

- `git --version`, `python3 --version` (mindestens 3.10), `codex --version` (geprüft wurde mit 0.180.0), `codex login status`.
- Welche Ordner liegen in `~/factory`? Welche Remotes haben sie (`git remote -v`)?
- Ist der RE mit dem Codex-Konto der Firma angemeldet? Das kann nur der RE sagen. Ein privates Konto ist ein Hindernis.
- Ist es der erste RE oder ein weiterer? Für weitere gelten Teil 3 bis 6; die Projekte sind dann schon eingerichtet.

Fehlt Python oder ist es zu alt, schlage `brew install python` vor, falls es `brew` gibt.

## Teil 1: Factory ins Firmen-GitLab

Nur der erste RE, einmal. Überspringe den Teil, wenn `requirement-factory` schon ein Remote `origin` im Firmen-GitLab hat.

1. Sperre zuerst den Rückweg nach GitHub: `git remote set-url --push github nicht-pushen`. Prüfe es mit `git remote -v`.
2. Der RE legt in GitLab ein leeres Projekt `requirement-factory` an: Sichtbarkeit **Private**, ohne README. Gibt es schon ein älteres Projekt mit diesem Namen, benennt der RE es vorher um und archiviert es. Es wird nicht gelöscht.
3. Der RE nennt dir die HTTPS-Adresse. Trage sie als `origin` ein und pushe `main`.

**Bestanden:** `git ls-remote origin main` zeigt denselben Commit wie `git rev-parse main`.

## Teil 2: Fachprojekt anbinden

Nur der erste RE, einmal je Fachprojekt. Überspringe den Teil, wenn auf dem Hauptbranch schon `factory-source.json` liegt.

1. Lass dir die HTTPS-Adresse des GitLab-Projekts geben und klone es nach `~/factory/fachprojekt`.
2. Bitte den RE, unter **Manage → Members** nachzusehen, wer das Projekt lesen kann. Dort stehen später alle Fragen und Entwürfe. Sind Personen dabei, die das nicht sehen dürfen, geht es erst weiter, wenn der RE das geklärt hat.
3. Bot anlegen: Fachprojekt → **Settings → Access tokens → Add new token**. Name `RE-Analyst`, Rolle **Maintainer** (der Bot merged angenommene Arbeit), Scope `api`, Ablaufdatum so spät wie erlaubt. Der RE legt den Token sofort im Passwortmanager ab. Alle REs nutzen denselben; ein zweiter Token wäre für die Factory ein anderer Bot. Später wird er mit **Rotate** verlängert. Fehlt der Menüpunkt, ist das ein Hindernis.
4. Installiere die Skills: `python3 scripts/install_factory_skills.py --with-maintenance` im Ordner `requirement-factory`. Das Skript schreibt in den persönlichen Skill-Ordner; beantrage dafür die Ausführung außerhalb der Sandbox.
5. Folge `requirement-factory/.agents/skills/initialize-factory/SKILL.md` für das Fachprojekt. Die Quelle ist dieses GitLab-Projekt, die KI ist `codex`. Den Token trägt der RE selbst ein; öffne ihm die Datei mit `open -e ~/factory/fachprojekt/.env.analyst`.
6. Der Einrichtungs-Merge-Request wird erst nach dem Ja des RE gemergt. Danach den Hauptbranch lokal aktualisieren.

**Bestanden:** `factory.md` und `factory-source.json` liegen auf dem Hauptbranch, und in `factory-source.json` steht `"engine": "codex"`.

## Teil 3: Zugänge auf diesem Mac

1. **Weitere REs zuerst:** Fachprojekt nach `~/factory/fachprojekt` klonen, Skills ohne `--with-maintenance` installieren, `.env.analyst.example` nach `.env.analyst` kopieren, `chmod 600`, Datei öffnen. Der RE fügt den gemeinsamen Token aus dem Passwortmanager ein.
2. **Persönlicher Zugang:** Der RE startet im zweiten Fenster die Klärungs-UI und folgt der Seite:

   ```sh
   cd ~/factory/fachprojekt
   python3 ../requirement-factory/scripts/factory_klaerung.py
   ```

3. **Azure DevOps von den Workern trennen:** Zeigt `codex mcp list` eine Anbindung, könnten die Worker sie auch benutzen. Verschiebe sie nach Rückfrage in ein eigenes Profil, wie in [azure-devops.md](azure-devops.md#mcp-nur-in-der-eigenen-sitzung) beschrieben. In diesem Abschnitt kann ein Token stehen. Zeige ihn deshalb nicht an, sondern verschiebe ihn mit einem kleinen Skript oder lass es den RE im Editor tun. Prüfe danach mit `codex mcp list` (leer) und `codex -p devops mcp list` (DevOps).

**Bestanden:** Die Klärungs-UI öffnet sich ohne Einrichtungsseite, und `codex mcp list` ist leer.

## Teil 4: Prüfbefehl

Der RE führt im zweiten Fenster aus:

```sh
cd ~/factory/fachprojekt
python3 ../requirement-factory/scripts/factory_check.py --mit-ki 2>&1 | tee -i ~/factory/pruefung.txt
```

Lies danach `~/factory/pruefung.txt`. Erkläre jede Zeile mit `FEHLT` und behebt eine nach der anderen. `--mit-ki` gibt am Ende jedem verwendeten Codex-Modell einen winzigen Auftrag. Das verbraucht etwas Kontingent und zeigt, ob das Firmenkonto die Modelle verwenden darf.

| Meldung | Nächster Schritt |
| --- | --- |
| Projektbot: „TLS und Verbindung prüfen“ | VPN prüfen. Erreicht `git` das GitLab, Python aber nicht, kennt Python vermutlich das Zertifikat der Firma nicht. Lies die Python-Version und ihre Herkunft (`which python3`) und schlage eine Lösung vor. Die Zertifikatsprüfung wird nie abgeschaltet. |
| „Worker käme auch an fremde Server“ | Sofort stoppen. Kein Starter, bis das behoben ist. |
| „Worker erreicht … nicht“ oder „könnte nicht committen“ | Codex aktualisieren und erneut prüfen. |
| Ein Modell „hat nicht gearbeitet“ | Frage den RE, welche Modelle `/model` in Codex anbietet. Schlage eine `factory-models.json` im Fachprojekt vor, siehe `scripts/factory_models.py`. Nur Codex-Modelle eintragen. |

Prüfe zusätzlich selbst, dass keine zweite KI erlaubt ist: `factory-models.json` fehlt im Fachprojekt oder nennt unter `providers` und `tasks` nur `codex`. Nur bei Codex begrenzt die Factory, welche Server ein Worker erreicht.

**Bestanden:** Die letzte Zeile lautet „Alles bereit. Der Starter kann laufen.“ und es gibt die Zeile `ok      Echter Lauf je Modell`.

## Teil 5: Probelauf

### Starter starten

Zweites Fenster, beim ersten RE:

```sh
cd ~/factory/fachprojekt
caffeinate -i python3 ../requirement-factory/scripts/factory_dispatch.py --project-root . --integrator watch 2>&1 | tee -ai ~/factory/starter.txt
```

Erst der Starter, dann die Labels: Ein Label, das vor dem allerersten Start gesetzt wurde, löst nichts aus. Dann das Label entfernen und neu setzen.

Weitere REs lassen `--integrator` weg. Es darf nur auf einem Mac laufen. Die Klärungs-UI läuft in einem dritten Fenster.

Lies `~/factory/starter.txt` nach jedem Schritt. Welche Worker gelaufen sind, zeigt im Fachprojekt `python3 ../requirement-factory/scripts/factory_activity.py --project-root . list` (dafür brauchst du eine Freigabe). Scheitert ein Worker, steht der Grund in `.git/factory-activity/<Lauf-ID>.jsonl`.

### Das erfundene Feature

Kann der RE in DevOps ein Testfeature anlegen, holt ihr es mit dem Skill `azure-devops`. Der RE startet dafür im dritten Fenster `codex -p devops` im Fachprojekt und sagt „Hol das Feature aus DevOps“ mit der Nummer. Sonst legt der RE das Issue in GitLab von Hand an. Es muss dem RE zugewiesen sein.

> **Besprechungsraum buchen**
>
> Mitarbeitende sollen einen Besprechungsraum für einen Zeitraum buchen können. Ein Raum darf nicht doppelt belegt sein. Wer gebucht hat, kann die Buchung wieder absagen.

### Schritt für Schritt

Der RE wartet nach jedem Schritt, bis im Starter „beendet“ steht. Ein Label, das während eines laufenden Workers gesetzt wird, kann verloren gehen.

| Nr. | Der RE | Im Starter steht | Danach im Issue |
| --- | --- | --- | --- |
| 1 | setzt `RE-Eingang` | `starte analyse`, dann `analyse beendet` | `RE-Analyse`, Fragen vom Bot |
| 2 | beantwortet die Fragen in der Klärungs-UI, eventuell mehrere Runden | `starte answer`, dann `answer beendet` | am Ende `RE-Umfang-zur-Sichtung` |
| 3 | setzt `RE-Umfang-bestaetigt` | `starte design`, dann `design beendet` | `RE-Design`, Merge Request mit den PBIs |
| 4 | schreibt eine Anmerkung zu einem PBI | `starte design-review` | geändertes PBI |
| 5 | setzt `RE-Ausarbeitung-bestaetigt` | `starte accept`, `Ausarbeitung … gemergt` | siehe unten |

Rückfragen zwischen den Workern (`consult`, `design-answer`) dürfen dazwischen auftauchen.

Schritt 5 enthält mehrere Worker, der Starter nennt aber nur `accept`. Das kann deshalb lange dauern. Prüfe mit `factory_activity.py list`, dass sie nacheinander gelaufen sind:

1. Der **Bot** merged die Ausarbeitung. Damit ist auch die Rolle Maintainer belegt.
2. Der **Analyst** gleicht das Konzept ab.
3. Der **Junior Engineer** liest das Ergebnis. Hat er Befunde, wertet der Analyst sie aus.
4. Der **UI-Designer** beginnt, wenn die PBIs „UI: nötig“ sagen. Das Feature steht dann auf `RE-UI-Design`. Er ist bisher noch nie mit echter KI gelaufen. Sein Ergebnis ist eine Beobachtung und entscheidet nicht über den Einsatz.

Stellt ein Worker dabei eine Frage, steht das Feature wieder auf `RE-Analyse`. Das ist kein Fehler: beantworten, bestätigen, weiter.

Der **Integrator** startet nur bei einem Anlass: wenn ein Worker „Betrifft auch: #…“ schreibt oder wenn drei Features angenommen sind. Bleibt er still, trage „nicht geprüft“ ein.

### Drei Zusatzprüfungen

1. **Abbruch.** Während eines Workers beendet der RE den Starter mit Strg+C und startet ihn neu. Erwartet: `unterbrochenes … abgeschlossen`, kein doppelter Kommentar im Issue.
2. **Ausgabe für DevOps.** Der RE führt im Fachprojekt `python3 ../requirement-factory/scripts/factory_devops.py export <Issue-Nummer>` aus und fügt ein PBI in DevOps ein. Der RE bestätigt, dass Listen, Akzeptanzkriterien und die Tabelle der Testfälle lesbar ankommen und keine internen IDs darin stehen. Für die Testfälle ist ein mehrzeiliges Feld nötig. Lässt es sich nicht ohne IT anlegen, kommen sie ans Ende der Beschreibung.
3. **Zwei REs.** Der zweite RE legt ein eigenes Issue an und lässt den eigenen Starter gleichzeitig laufen. Erwartet: Jeder Starter bearbeitet nur die Issues der eigenen Person. Geeignet ist dieses Feature, weil es das erste berührt:

   > **Besprechungsraum sperren**
   >
   > Die Hausverwaltung soll einen Raum für einen Zeitraum sperren können, zum Beispiel wegen Reparaturen. Bestehende Buchungen in diesem Zeitraum müssen berücksichtigt werden.

**Bestanden:** Schritte 1 bis 5 sind belegt, bei Schritt 5 mindestens bis zum Junior Engineer.

## Teil 6: Entscheidung

Fülle die Tabelle aus dem Protokoll und zeige sie dem RE.

| Kriterium | Pflicht | Beleg |
| --- | --- | --- |
| Firmenkonto bei Codex, nur berechtigte Personen im Fachprojekt | ja | Aussage des RE |
| Prüfbefehl mit `--mit-ki` ohne `FEHLT`, auf jedem beteiligten Mac | ja | `pruefung.txt` |
| Nur Codex als KI | ja | `factory-source.json`, `factory-models.json` |
| Vom Eingang bis zur Annahme samt Merge und Junior Engineer | ja | Starter, Laufliste, Issue |
| Abbruch und Fortsetzung | ja | Starter, Issue |
| Ausgabe für DevOps lesbar und ohne interne IDs | ja | Aussage des RE |
| Zwei REs gleichzeitig | erst, wenn der zweite RE mitarbeitet | beide Starter |
| UI-Designer und Integrator | nein, Beobachtung festhalten | Laufliste |

- **Alle Pflichtpunkte bestanden:** Empfiehl den Einsatz mit einem kleinen echten Feature. Entscheiden muss der RE.
- **Ein Pflichtpunkt fehlt:** Empfiehl, noch zu warten. Nenne das Hindernis, was ihr versucht habt und was als Nächstes hilft.

Fasse zum Schluss für den RE zusammen: was geklappt hat, was nicht, und was beim nächsten Mal zuerst ansteht. Biete eine Fassung des Protokolls an, die der RE außerhalb der Firma weitergeben kann. Sie enthält keine Kundentexte, Namen, Adressen oder Tokens. Der RE liest sie vor dem Weitergeben.

Die Testfeatures schließt der RE danach selbst. Ihre PBIs liegen auf dem Hauptbranch; schlage einen Merge Request vor, der sie und ihre Einträge in den Fachmodellen entfernt, damit spätere Worker sie nicht für echt halten.

# Austausch mit Azure DevOps

Stand: 27. Dezember 2026. Azure DevOps wird nur gelesen. Was dort ankommt, legt der RE von Hand an (Entscheidung RE, 26. Dezember 2026). Der Skill [azure-devops](.agents/skills/azure-devops/SKILL.md) führt durch beide Richtungen, das Skript `scripts/factory_devops.py` erledigt die festen Schritte. Das Skript selbst hat keine Verbindung zu Azure DevOps.

Voraussetzung ist der persönliche Zugang aus der [Klärungs-UI](klaerungs-ui.md#einmalig-persönlicher-zugang).

## Ein Feature übernehmen

Beispiel: „Hol Feature 4711.“

1. Die KI in der Sitzung des RE liest Titel und Beschreibung per MCP und zeigt sie dem RE.
2. Nach seinem Ja entsteht daraus ein Feature-Issue unter seinem Namen, das ihm zugewiesen ist. Die letzte Zeile lautet „Quelle: Azure DevOps, Feature 4711“.
3. Der RE startet die Analyse mit `RE-Eingang`.

Azure DevOps wird dafür einmal je Feature gelesen. Die Worker bekommen keinen Zugang. Das Issue hat eine eigene Nummer; GitLab vergibt sie selbst.

## Die fertigen PBIs ausgeben

Beispiel: „Gib Feature 12 für DevOps aus.“ Hier zählt die Nummer des Feature-Issues. Das Skript öffnet `devops-fassung/feature-12.html` im Fachprojekt. Die Datei bleibt auf dem Rechner, Git ignoriert sie. Jedes Feld hat einen Kopierknopf. In der Zwischenablage liegen formatierter Text und Markdown; das Feld in Azure DevOps nimmt, was es versteht.

Ausgegeben werden nur angenommene Features (`RE-Ausarbeitung-bestaetigt`), gelesen aus dem Hauptbranch.

### Was in Azure DevOps ankommt

| Feld | Inhalt aus dem PBI |
| --- | --- |
| Title | Titel ohne PBI-ID |
| Description | Ergebnis und Nutzen, Umfang und Ausschlüsse, benötigte Vorleistungen („Setzt voraus“) |
| Acceptance Criteria | Akzeptanzkriterien als nummerierte Liste ohne AK-ID |
| Testfälle | Testfälle als Tabelle; die Spalte „Kriterium“ nennt die Nummer aus der Liste |

„Testfälle“ ist ein eigenes Feld (Entscheidung RE, 27. Dezember 2026). Es muss in Azure DevOps ein mehrzeiliges Textfeld sein, sonst geht die Tabelle verloren.

Fachliche Grundlagen, Questions, Reviewstand und die Liste gelieferter Vorleistungen bleiben im Fachprojekt.

### Was mit internen IDs geschieht

| Im PBI | In der DevOps-Fassung |
| --- | --- |
| `AK-12-01-03`, `TF-12-01-02` | „Kriterium 3“, „Testfall 2“, gezählt nach der Reihenfolge im PBI |
| `PBI-12-02` | PBI „Retoure ablehnen“ |
| `#15` | Feature „Lagerort pflegen“ |
| `(AN-12-01)` und andere Verweise auf Annahmen, Regeln, Entscheidungen oder Kommentare in Klammern | entfallen samt Klammer |
| Text in Backticks, zum Beispiel `` `A-01` `` | bleibt unverändert, das sind Beispieldaten |

Das Skript arbeitet mit festen Regeln und ohne KI. Kann es eine Angabe nicht ersetzen, bricht es ab und nennt alle Fundstellen. Eine halb bereinigte Fassung entsteht nicht.

Nach dem Anlegen führt Azure DevOps für die Umsetzung. Fachliche Änderungen beginnen weiter im Feature-Issue; danach wird die Fassung neu ausgegeben und der RE überträgt die geänderten Felder.

## MCP nur in der eigenen Sitzung

Worker lesen nie aus DevOps. Steht die Anbindung in der normalen Codex-Konfiguration, wäre sie aber auch für jeden Worker offen. Sie gehört deshalb in ein eigenes Codex-Profil: Der Abschnitt `[mcp_servers.…]` wandert aus `~/.codex/config.toml` in die Datei `~/.codex/devops.config.toml`. Danach gilt:

- `codex -p devops` startet eine Sitzung mit DevOps.
- `codex` und der Starter kennen DevOps nicht.

Ob noch eine Anbindung für Worker offen ist, zeigt `factory_check.py` ([Einrichtung prüfen](label-automatisierung.md#einrichtung-prüfen)).

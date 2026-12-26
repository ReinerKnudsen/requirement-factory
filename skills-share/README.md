# Ergänzender Skill aus einer lokalen Installation

Dieser Skill wurde in unserer Arbeit zusätzlich zu den im Repository definierten Skills verwendet. Hier liegt eine weitergebbare Kopie seiner Anweisungen und Laufzeitdateien. Der ebenfalls genutzte PDF-Skill stammt aus dem OpenAI Codex PDF-Paket und wird je Rechner installiert, nicht hier kopiert.

| Skill | Herkunft | Verwendung |
| --- | --- | --- |
| `remarkable-sync` | lokale Codex-Installation des RE | Markdown-PDFs formatieren und über `rmapi` hochladen. `to-remarkable.sh` und `print.css` sind enthalten. Personengebundene Hinweise und Installationsorte wurden aus der Skillbeschreibung entfernt. |

## Bereitstellen

Codex erkennt projektbezogene Skills unter `.agents/skills/`. Der Inhalt aus `remarkable-sync/` kann dorthin kopiert werden. Wenn im Ziel bereits ein gleichnamiger Skill liegt, zuerst vergleichen und nicht überschreiben.

Der reMarkable-Skill benötigt `marked`, einen Chromium-basierten Browser, `rmapi` und eine lokale reMarkable-Anmeldung. `rmapi`-Anmeldedaten gehören ausschließlich in den persönlichen lokalen Speicher und dürfen nie ins Repository kopiert werden. Uploads benötigen Netzwerkzugriff. Anmeldung und Einrichtung sind pro Rechner separat.

## Layout

Das für dieses Repository gespeicherte reMarkable-Layout ist in `exports/remarkable-layout.json` festgelegt. Diese Konfiguration wird vom lokalen Playbook-Renderer verwendet. Der allgemeine `remarkable-sync`-Skriptpfad formatiert Markdown nach seinem eigenen CSS; zum Erzeugen des Playbook-PDFs daher den Renderer im Repository verwenden und das fertige PDF direkt hochladen.

## Abgrenzung

Die übrigen lokalen Skills, die wir verwenden, sind bereits unter `.agents/skills/` im Repository abgelegt. `engineer-requirements` stammt aus einer persönlichen Installation und widerspricht Teilen unserer aktuellen Rollen-/Methodenregeln; OpenSpec ist eine optionale, noch nicht eingeführte Ergänzung. Beide werden hier nicht als aktuelle Arbeits-Skills weitergegeben. Wenn OpenSpec später beschlossen wird, nehmen wir die benötigten Skills gezielt und mit ihrer unterstützten Lizenz/Version auf.

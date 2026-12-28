#!/usr/bin/env python3
"""Der "Bothelfer": Darüber lesen und schreiben alle Worker in den Issues des Fachprojekts.

Welche Quelle (GitHub, GitLab oder Linear) gemeint ist, steht in factory-source.json.
Der Token kommt aus .env.analyst und wird nie ausgegeben. Das Ergebnis ist immer genau
ein JSON-Objekt, damit eine KI es zuverlässig auswerten kann.

Diese Datei ist nur der Einstieg. Alle Befehle stehen in factory_source/cli.py.

Beispiele:

    python3 analyst_source.py --project-root <checkout> check       Zugang prüfen
    python3 analyst_source.py --project-root <checkout> dialog 12   Feature 12 samt Kommentaren lesen
"""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from factory_source import registry  # noqa: E402,F401
from factory_source.cli import main  # noqa: E402

if __name__ == '__main__':
    sys.exit(main())

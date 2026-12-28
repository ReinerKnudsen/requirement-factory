#!/usr/bin/env python3
"""Startet die Klärungs-UI für das Fachprojekt im aktuellen Ordner.

Die Klärungs-UI ist eine Webseite auf dem eigenen Rechner. Der RE sieht dort Fragen, Annahmen,
PBIs und UI-Entwürfe seiner Features und antwortet unter seinem eigenen Namen. Dieses Skript
startet nur den Server und öffnet den Browser; die Logik liegt im Ordner klaerung/.

Beispiel:

    python3 <factory>/scripts/factory_klaerung.py --project-root .
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
import webbrowser

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '.agents/skills/use-analyst/scripts'))
from factory_source.common import AccessError  # noqa: E402
from factory_source.config import CONFIG_NAME  # noqa: E402
from klaerung.access import Workspace  # noqa: E402
from klaerung.server import create_server  # noqa: E402


def main(argv=None):
    """Prüft den Ordner, startet den Server und läuft bis Strg+C.

    Args:
        argv (list[str] | None): Argumente der Kommandozeile; None bedeutet: die echten aus sys.argv.

    Returns:
        int: Exitcode: 0 nach dem Beenden, 2, wenn der Start nicht möglich ist.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--project-root', type=Path, default=Path.cwd(), help='Fachrepo; Standard: aktueller Ordner')
    parser.add_argument('--port', type=int, default=8770)
    parser.add_argument('--no-browser', action='store_true', help='Browser nicht automatisch öffnen')
    args = parser.parse_args(argv)
    if not (args.project_root / CONFIG_NAME).is_file():
        print(f'In {args.project_root.resolve()} liegt keine {CONFIG_NAME}. '
              'Bitte zuerst in den Ordner des Fachprojekts wechseln.', file=sys.stderr)
        return 2
    try:
        server = create_server(Workspace(args.project_root), args.port)
    except AccessError as error:
        print(error, file=sys.stderr)
        return 2
    except OSError:
        print(f'Port {args.port} ist belegt. Läuft die Klärungs-UI schon? Sonst einen anderen mit --port wählen.',
              file=sys.stderr)
        return 2
    url = f'http://127.0.0.1:{server.server_port}'
    print(f'Klärungs-UI: {url}  (beenden mit Strg+C)', flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.RequestHandlerClass.chat.close()
        server.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main())

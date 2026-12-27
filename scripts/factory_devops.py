#!/usr/bin/env python3
"""Exchange with Azure DevOps for the product project in the current folder (standard library only).

export: a local page with the accepted PBIs of a feature, without internal IDs, for copying by hand.
intake: a feature issue from a feature that the RE's AI session has read from Azure DevOps.

Neither command talks to Azure DevOps.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
import webbrowser

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '.agents/skills/use-analyst/scripts'))
from factory_source.common import AccessError  # noqa: E402
from factory_source.config import CONFIG_NAME  # noqa: E402
from devops.export import Export  # noqa: E402
from devops.intake import take_over  # noqa: E402
from devops.page import render  # noqa: E402
from klaerung.access import Workspace, keep_out_of_git  # noqa: E402

FOLDER = 'devops-fassung'


def export(workspace, number):
    """Write the page and return its path."""
    source = workspace.connected()
    page = render(*Export(source, workspace.pbi_reader, workspace.config.url).feature(number))
    keep_out_of_git(workspace.root, f'{FOLDER}/')
    path = workspace.root / FOLDER / f'feature-{number}.html'
    path.parent.mkdir(exist_ok=True)
    path.write_text(page, encoding='utf-8')
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--project-root', type=Path, default=Path.cwd(), help='Fachrepo; Standard: aktueller Ordner')
    commands = parser.add_subparsers(dest='command', required=True)
    out = commands.add_parser('export', help='DevOps-Fassung der angenommenen PBIs erzeugen')
    out.add_argument('issue', type=int, help='Nummer des Feature-Issues')
    out.add_argument('--no-browser', action='store_true', help='Seite nicht automatisch öffnen')
    take = commands.add_parser('intake', help='Aus Azure DevOps gelesenes Feature als Issue anlegen')
    take.add_argument('number', type=int, help='Nummer des Features in Azure DevOps')
    take.add_argument('--title', required=True)
    take.add_argument('--text-file', type=Path, required=True, help='Beschreibung als reiner Text')
    args = parser.parse_args(argv)
    if not (args.project_root / CONFIG_NAME).is_file():
        print(f'In {args.project_root.resolve()} liegt keine {CONFIG_NAME}. '
              'Bitte zuerst in den Ordner des Fachprojekts wechseln.', file=sys.stderr)
        return 2
    try:
        workspace = Workspace(args.project_root)
        if workspace.source is None:
            raise AccessError('Dein persönlicher Zugang fehlt oder ist abgelaufen. Bitte einmal die Klärungs-UI starten '
                              'und dort einrichten.')
        if args.command == 'export':
            path = export(workspace, args.issue)
            print(f'DevOps-Fassung: {path}')
            if not args.no_browser:
                webbrowser.open(path.as_uri())
        else:
            issue = take_over(workspace.source, args.number, args.title, args.text_file.read_text(encoding='utf-8'))
            print(f'Feature-Issue angelegt: {workspace.source.issue_url(issue["iid"])}')
    except (AccessError, OSError) as error:
        print(error, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())

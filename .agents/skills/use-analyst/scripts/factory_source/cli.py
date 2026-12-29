"""Kommandozeile des Bothelfers. Zwei Einstiege teilen sich diese Umsetzung:

    analyst_source.py --project-root <checkout> <befehl> ...
        liest die Quelle aus factory-source.json
    analyst_gitlab.py / analyst_linear.py --project-root ... --project-url ... <befehl>
        ältere Form mit ausdrücklicher URL

Ablauf: Befehl auswerten (add_commands), verbinden (connect), ausführen (run) und das
Ergebnis als genau ein JSON-Objekt ausgeben (report). Der Token wird nie ausgegeben.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .common import ENV_NAME, PHASES, AccessError, local_token
from .model import as_dict

LEGACY = ('show', 'comments', 'comment', 'describe', 'labels', 'phase')
CANONICAL = ('feature', 'dialog', 'draft')


def add_commands(parser, canonical):
    """Legt alle Befehle mit ihren Argumenten an.

    Args:
        parser (ArgumentParser): Parser, der die Befehle aufnimmt.
        canonical (bool): True ergänzt die neueren Befehle feature, dialog, draft und features.
    """
    commands = parser.add_subparsers(dest='operation', required=True)
    commands.add_parser('check')
    commands.add_parser('setup-labels', help='Fehlende RE-Phasenlabels anlegen (GitHub, GitLab)')
    if canonical:
        commands.add_parser('features', help='Alle offenen Features mit Titel, Phase und Anliegen auflisten')
    for name in LEGACY + (CANONICAL if canonical else ()):
        command = commands.add_parser(name)
        command.add_argument('issue', type=int, help='Nummer im Projekt, Repository oder Team')
        if name == 'comments':
            command.add_argument('--page', type=int, default=1)
        if name in ('comment', 'describe', 'draft'):
            command.add_argument('--body-file', type=Path, required=True)
        if name in ('describe', 'phase', 'draft'):
            command.add_argument('--expected-version', '--expected-updated-at', dest='expected', required=True)
        if name == 'phase':
            command.add_argument('phase_name', choices=PHASES)
        if name == 'labels':
            command.add_argument('--add', action='append', default=[])
            command.add_argument('--remove', action='append', default=[])


def run(bot, args):
    """Führt genau einen Befehl aus.

    Args:
        bot (Connector): Verbindung zur Quelle.
        args (Namespace): Ausgewertete Kommandozeile.

    Returns:
        dict: Ergebnis des Befehls.

    Raises:
        AccessError: Wenn die Quelle den Befehl nicht kennt oder der Text nicht erlaubt ist.
    """
    op = args.operation
    if op == 'check': return bot.check()
    if op == 'setup-labels':
        if not callable(getattr(bot, 'setup_labels', None)):
            raise AccessError('Diese Quelle legt Phasenlabels nicht selbst an; siehe Skill initialize-factory.')
        return bot.setup_labels()
    if op == 'features':
        try:
            return {'features': bot.overview()}
        except NotImplementedError:
            raise AccessError('Diese Quelle kann Features noch nicht auflisten.') from None
    if op == 'show': return bot.show(args.issue)
    if op == 'feature': return as_dict(bot.feature(args.issue))
    if op == 'dialog': return bot.summary(args.issue)
    if op == 'comments': return bot.comments(args.issue, args.page)
    if op == 'phase': return bot.phase(args.issue, args.phase_name, args.expected)
    if op == 'labels': return bot.labels(args.issue, args.add, args.remove)
    # Ab hier folgen nur noch Befehle, die einen Text aus einer Datei veröffentlichen. Die Datei mit
    # dem Token darf nie dieser Text sein.
    if args.body_file.resolve() == (args.project_root / ENV_NAME).resolve():
        raise AccessError('Die Zugangsdatei ist kein Beitragstext.')
    text = args.body_file.read_text(encoding='utf-8-sig')
    if op == 'comment': return bot.write(args.issue, 'comment', text)
    if op == 'draft': return bot.update_draft(args.issue, text, args.expected)
    return bot.write(args.issue, 'describe', text, args.expected)


def report(connect, args):
    """Verbindet, führt aus und gibt das Ergebnis aus.

    Fehler erscheinen ebenfalls als JSON, aber ohne Rohantwort der Quelle und ohne Token.

    Args:
        connect (Callable): Stellt die Verbindung her und gibt (token, bot) zurück.
        args (Namespace): Ausgewertete Kommandozeile.

    Returns:
        int: Exitcode: 0 bei Erfolg, 2 bei einem Fehler.
    """
    token = None
    try:
        token, bot = connect()
        result = run(bot, args)
        print(json.dumps(result, ensure_ascii=False, default=str).replace(token, '[REDACTED]'))
        return 0
    except (AccessError, OSError, UnicodeError, ValueError, TypeError, KeyError) as error:
        message = str(error) if isinstance(error, AccessError) else 'Zugriff oder Eingabedatei nicht auswertbar.'
        print(json.dumps({'error': message.replace(token, '[REDACTED]') if token else message}, ensure_ascii=False))
        return 2


def legacy_main(impl, argv=None, description=None):
    """Führt die älteren Helfer aus, bei denen die Quelle über --project-url kommt.

    Der Transport wird aus impl.Transport gebaut, damit Tests ihn am Skript ersetzen können.

    Args:
        impl (object): Das aufrufende Skript mit Analyst, Transport und project_location.
        argv (list[str] | None): Argumente der Kommandozeile; None bedeutet: die echten aus sys.argv.
        description (str | None): Text für --help.

    Returns:
        int: Exitcode: 0 bei Erfolg, 2 bei einem Fehler.
    """
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--project-root', type=Path, required=True)
    parser.add_argument('--project-url', required=True)
    add_commands(parser, canonical=True)
    args = parser.parse_args(argv)

    def connect():
        """Prüft die URL, liest den Token und verbindet.

        Returns:
            tuple: Token und Connector.
        """
        impl.project_location(args.project_url)
        token = local_token(args.project_root, impl.Analyst.token_key)
        transport = impl.Transport(*impl.transport_args(args.project_url, token))
        return token, impl.Analyst(args.project_url, token, transport)

    return report(connect, args)


def main(argv=None):
    """Führt den Bothelfer mit der Quelle aus factory-source.json aus.

    Args:
        argv (list[str] | None): Argumente der Kommandozeile; None bedeutet: die echten aus sys.argv.

    Returns:
        int: Exitcode: 0 bei Erfolg, 2 bei einem Fehler.
    """
    from . import registry
    parser = argparse.ArgumentParser(description='Zugriff des Analysten auf die Requirement-Quelle aus factory-source.json.')
    parser.add_argument('--project-root', type=Path, required=True)
    add_commands(parser, canonical=True)
    args = parser.parse_args(argv)

    def connect():
        """Öffnet die Quelle aus factory-source.json.

        Returns:
            tuple: Token und Connector.
        """
        cfg, bot = registry.open_source(args.project_root)
        return bot.token, bot

    return report(connect, args)

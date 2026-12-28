#!/usr/bin/env python3
"""Hülle um Mistral Vibe, damit die Factory es wie die anderen KIs behandeln kann.

Vibe braucht drei Dinge, die bei Claude Code und Codex je eine Option sind. Das erledigt dieses Skript:

1. Einstellungen. Es schreibt eine eigene Konfiguration in einen Ordner der Factory (VIBE_HOME).
   Das persönliche ~/.vibe bleibt unberührt, und kein persönliches Werkzeug, kein Connector und
   kein Recht erreicht einen Worker.
2. Modell und Rechte, aus der Kommandozeile (siehe factory_engine.py).
3. Ergebnis. Vibe schreibt die Tokens in eine Datei, nicht in seine Ausgabe. Die Hülle ergänzt
   die Ausgabe um dieselben zwei Zeilen, die Claude Code schreibt. Verbrauch, Berichte und Chat
   lesen sie dadurch ohne Sonderfall.

Beispiel (der Prompt kommt über die Standardeingabe):

    python3 factory_vibe.py --kind chat --model mistral-large-4-0 --thinking medium \\
        --commands ls,grep --tools read_file,bash
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

API_BASE = 'https://api.mistral.ai/v1'
HOMES = Path.home() / '.requirement-factory' / 'vibe'
# Vibe erlaubt von sich aus weitere Lesebefehle, solange man ihm nicht sagt, dass das schon geschehen ist.
APPLIED_MIGRATIONS = ['bash_read_only_defaults_v1']


def config(model, commands):
    """Baut den Text der config.toml: ein Modell, keine Verbindungen nach außen, Shell nur für commands.

    Args:
        model (str | None): Name des Modells; None nimmt die Voreinstellung von Vibe.
        commands (Iterable[str]): Programme, die die Shell ausführen darf.

    Returns:
        str: TOML-Text.
    """
    settings = {'enable_telemetry': False, 'enable_update_checks': False, 'enable_auto_update': False,
                'enable_model_catalog': False, 'enable_connectors': False, 'enable_mcp': False,
                'applied_migrations': APPLIED_MIGRATIONS}
    if model:
        settings = {'active_model': model, **settings}
    lines = [f'{key} = {json.dumps(value)}' for key, value in settings.items()]
    lines += ['', '[[providers]]', 'name = "mistral"', f'api_base = {json.dumps(API_BASE)}',
              'api_key_env_var = "MISTRAL_API_KEY"', 'backend = "mistral"']
    if model:
        lines += ['', '[[models]]', f'name = {json.dumps(model)}', 'provider = "mistral"', f'alias = {json.dumps(model)}']
    lines += ['', '[tools.bash]', 'permission = "ask"', f'allowlist = {json.dumps(list(commands))}']
    return '\n'.join(lines) + '\n'


def prepare_home(kind, model, commands):
    """Legt den Ordner mit der Konfiguration an.

    Je Art der Arbeit und Modell gibt es einen eigenen, damit parallele Läufe sich nicht gegenseitig
    die Einstellungen ändern.

    Args:
        kind (str): "worker", "chat" oder "text".
        model (str | None): Name des Modells; None nimmt die Voreinstellung von Vibe.
        commands (Iterable[str]): Programme, die die Shell ausführen darf.

    Returns:
        Path: Der Ordner für VIBE_HOME.
    """
    home = HOMES / f'{kind}-{model or "default"}'
    home.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=home, delete=False) as file:
        file.write(config(model, commands))
    os.replace(file.name, home / 'config.toml')
    return home


def project_settings(folder):
    """Prüft, ob das Fachprojekt einen Ordner .vibe enthält; er könnte die Rechte eines Laufs erweitern.

    Args:
        folder (Path): Ordner des Fachprojekts.

    Returns:
        bool: True, wenn es solche Einstellungen gibt.
    """
    tracked = subprocess.run(['git', '-C', str(folder), 'ls-files', '--', '.vibe', '*/.vibe/*'],
                             capture_output=True, text=True).stdout.strip()
    return bool(tracked) or (Path(folder) / '.vibe').exists()


def arguments(args, report):
    """Übersetzt die Argumente dieses Skripts in die von Vibe.

    Args:
        args (Namespace): Ausgewertete Kommandozeile.
        report (str): Ordner, in den Vibe seine Auswertung schreibt.

    Returns:
        list[str]: Programm mit Argumenten.
    """
    command = ['vibe', '-p', '--output', 'streaming', '--output-dir', str(report)]
    if args.thinking:
        command += ['--thinking', args.thinking]
    # '*' schaltet jedes Werkzeug aus; eine Liste erlaubt nur die genannten.
    for tool in args.tools.split(',') if args.tools else []:
        command += ['--enabled-tools', tool]
    if not args.tools:
        command += ['--disabled-tools', '*']
    if args.trust:  # liest AGENTS.md des Fachprojekts, wie die anderen KIs auch
        command.append('--trust')
    for folder in args.add_dir:
        command += ['--add-dir', folder]
    if args.resume:
        command += ['--resume', args.resume]
    return command


def answer_of(event):
    """Liest den Text einer Antwort aus einem Ereignis von Vibe.

    Args:
        event (dict): Ein Ereignis aus der Ausgabe.

    Returns:
        str: Der Text; leer, wenn das Ereignis keine Antwort ist.
    """
    if event.get('type') != 'message' or event.get('role') != 'assistant':
        return ''
    return ''.join(part.get('text') or '' for part in event.get('content') or [] if part.get('type') == 'text')


def result_line(export, model, session, answer, code):
    """Baut die Abschlusszeile in der Form von Claude Code.

    Args:
        export (dict): Inhalt der export.json von Vibe, darin die Tokens.
        model (str | None): Name des Modells; None nimmt die Voreinstellung von Vibe.
        session (str | None): Kennung des Gesprächs.
        answer (str): Letzte Antwort.
        code (int): Exitcode von Vibe.

    Returns:
        dict: Das Ereignis vom Typ "result".
    """
    failed = code != 0 or bool(export.get('error'))
    line = {'type': 'result', 'subtype': 'error' if failed else 'success', 'is_error': failed,
            'session_id': export.get('session_id') or session,
            'result': (export.get('error') or answer) if failed else answer}
    usage = export.get('usage') or {}
    if usage.get('total_tokens'):
        cached = usage.get('cached_input_tokens') or 0
        line['modelUsage'] = {model or 'mistral': {
            'inputTokens': usage.get('input_tokens', 0) - cached, 'cacheReadInputTokens': cached,
            'outputTokens': usage.get('output_tokens', 0)}}
    return line


def emit(event):
    """Gibt ein Ereignis als JSON-Zeile aus.

    Args:
        event (dict): Das Ereignis.
    """
    print(json.dumps(event, ensure_ascii=False), flush=True)


def read_json(path):
    """Liest eine JSON-Datei.

    Args:
        path (Path): Pfad der Datei.

    Returns:
        dict: Der Inhalt; leer, wenn die Datei fehlt oder ungültig ist.
    """
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def main(argv=None):
    """Startet Vibe, reicht seine Ausgabe durch und ergänzt Anfangs- und Abschlusszeile.

    Args:
        argv (list[str] | None): Argumente der Kommandozeile; None bedeutet: die echten aus sys.argv.

    Returns:
        int: Exitcode von Vibe; 2 bei einem Ordner .vibe im Projekt, 127, wenn Vibe fehlt.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--kind', choices=('worker', 'chat', 'text'), required=True)
    parser.add_argument('--model')
    parser.add_argument('--thinking')
    parser.add_argument('--commands', default='', help='Programme, die die Shell ausführen darf')
    parser.add_argument('--tools', default='', help='Erlaubte Werkzeuge; ohne Angabe keines')
    parser.add_argument('--add-dir', action='append', default=[])
    parser.add_argument('--trust', action='store_true')
    parser.add_argument('--resume')
    args = parser.parse_args(argv)
    if args.trust and project_settings(Path.cwd()):
        print('Fehler: Das Projekt enthält einen Ordner .vibe. Er könnte die Rechte des Workers erweitern; '
              'bitte entfernen.', file=sys.stderr)
        return 2
    home = prepare_home(args.kind, args.model, [c for c in args.commands.split(',') if c])
    with tempfile.TemporaryDirectory(prefix='factory-vibe-') as report:
        try:
            child = subprocess.Popen(arguments(args, report), env={**os.environ, 'VIBE_HOME': str(home)},
                                     stdout=subprocess.PIPE, text=True, encoding='utf-8')
        except FileNotFoundError:
            print('Fehler: Das Programm „vibe“ (Mistral Vibe) ist nicht installiert.', file=sys.stderr)
            return 127
        # Beendet ein Starter diese Hülle, darf der Worker nicht weiterlaufen.
        signal.signal(signal.SIGTERM, lambda *_: child.terminate())
        session, answer = args.resume, ''
        for line in child.stdout:
            try:
                event = json.loads(line)
            except ValueError:
                event = None
            if isinstance(event, dict):
                if event.get('sessionId') and not session:
                    session = event['sessionId']
                    emit({'type': 'system', 'subtype': 'init', 'session_id': session, 'model': args.model})
                answer = answer_of(event) or answer
            print(line, end='', flush=True)
        code = child.wait()
        line = result_line(read_json(Path(report) / 'export.json'), args.model, session, answer, code)
        if code == 0 or line['result']:  # ohne eigenen Grund steht in der Fehlerausgabe, warum es gescheitert ist
            emit(line)
    return code


if __name__ == '__main__':
    sys.exit(main())

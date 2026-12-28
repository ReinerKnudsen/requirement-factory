#!/usr/bin/env python3
"""Runs Mistral Vibe so that the rest of the factory can treat it like the other engines.

Vibe needs three things that are a single option for Claude Code and Codex. This wrapper does them:

1. Settings. It writes its own config into a folder of the factory (VIBE_HOME), so the personal
   ~/.vibe stays untouched and no personal tool, connector or permission reaches a worker.
2. Model and rights, from the command line (see factory_engine.py).
3. Result. Vibe puts the token count into a file, not into its output. The wrapper ends the output
   with the same two lines Claude Code writes, so usage, reports and chat read them unchanged.

Example (the prompt comes from stdin):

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
# Vibe adds more read commands to an allowlist unless it is told that it already did.
APPLIED_MIGRATIONS = ['bash_read_only_defaults_v1']


def config(model, commands):
    """config.toml: one model, nothing that phones home or connects elsewhere, shell only for `commands`."""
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
    """One folder per kind of work and model, so parallel runs never rewrite each other's settings."""
    home = HOMES / f'{kind}-{model or "default"}'
    home.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=home, delete=False) as file:
        file.write(config(model, commands))
    os.replace(file.name, home / 'config.toml')
    return home


def project_settings(folder):
    """A .vibe folder in the product repo could widen the rights of a trusted run."""
    tracked = subprocess.run(['git', '-C', str(folder), 'ls-files', '--', '.vibe', '*/.vibe/*'],
                             capture_output=True, text=True).stdout.strip()
    return bool(tracked) or (Path(folder) / '.vibe').exists()


def arguments(args, report):
    command = ['vibe', '-p', '--output', 'streaming', '--output-dir', str(report)]
    if args.thinking:
        command += ['--thinking', args.thinking]
    # '*' switches every tool off; a list allows only these.
    for tool in args.tools.split(',') if args.tools else []:
        command += ['--enabled-tools', tool]
    if not args.tools:
        command += ['--disabled-tools', '*']
    if args.trust:  # reads AGENTS.md of the product repo, as the other engines do
        command.append('--trust')
    for folder in args.add_dir:
        command += ['--add-dir', folder]
    if args.resume:
        command += ['--resume', args.resume]
    return command


def answer_of(event):
    """The text of an assistant message in Vibe's output, else ''."""
    if event.get('type') != 'message' or event.get('role') != 'assistant':
        return ''
    return ''.join(part.get('text') or '' for part in event.get('content') or [] if part.get('type') == 'text')


def result_line(export, model, session, answer, code):
    """The closing line in the form of Claude Code, with the tokens Vibe wrote into export.json."""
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
    print(json.dumps(event, ensure_ascii=False), flush=True)


def read_json(path):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def main(argv=None):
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
        # A starter that ends this wrapper must not leave the worker running.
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
        if code == 0 or line['result']:  # without a reason of its own, stderr says why it failed
            emit(line)
    return code


if __name__ == '__main__':
    sys.exit(main())

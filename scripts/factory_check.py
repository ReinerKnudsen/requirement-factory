#!/usr/bin/env python3
"""Check on this computer whether everything for the local starter is in place.

Run it in the folder of the product project. It starts no AI and changes nothing in the
source. Example of its output:

    ok      Python 3.12
    ok      Projektbot: Rolle reicht zum Mergen
    FEHLT   Codex-Anmeldung: Bitte einmal „codex login“ ausführen.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

SKILL_SCRIPTS = Path(__file__).resolve().parents[1] / '.agents/skills/use-analyst/scripts'
OLDEST_PYTHON = (3, 10)
OUTSIDE = 'https://example.com'  # any server that is not on the list of a worker

# Runs inside the sandbox of a worker: the same accesses a worker needs, and one it must not have.
PROBE = '''
import subprocess, sys, urllib.request
helper, root, shared, outside = sys.argv[1:]
def step(name, action):
    try: action(); print(name, flush=True)
    except Exception: pass
def run(*command): subprocess.run(command, check=True, capture_output=True, timeout=60)
def write():
    from pathlib import Path
    file = Path(shared) / 'factory-check'; file.write_text(''); file.unlink()
step('source', lambda: run(sys.executable, helper, '--project-root', root, 'check'))
step('git', write)
step('login', lambda: run('git', '-C', root, 'ls-remote', 'origin', 'HEAD'))
step('outside', lambda: urllib.request.urlopen(outside, timeout=10))
'''


class Problem(Exception):
    """Something is missing; the text says what to do about it."""


def run(*command, cwd=None, timeout=90):
    try:
        return subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                              stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as error:
        return subprocess.CompletedProcess(command, 1, '', str(error))


class Check:
    """Holds what the steps find out, because later steps build on earlier ones."""

    def __init__(self, root):
        self.root = root
        self.cfg = self.bot = None

    def project(self):
        from factory_source import config
        top = run('git', '-C', str(self.root), 'rev-parse', '--show-toplevel')
        if top.returncode:
            raise Problem('Dieser Ordner ist kein Git-Projekt. Bitte zuerst in den Ordner des Fachprojekts wechseln.')
        self.root = Path(top.stdout.strip())
        self.cfg = config.load(self.root)
        remote = run('git', '-C', str(self.root), 'remote', 'get-url', 'origin').stdout.strip()
        expected = (self.cfg.repository or self.cfg.url).rstrip('/').removesuffix('.git')
        if remote.removesuffix('.git') != expected:
            raise Problem(f'Das Projekt muss über HTTPS geklont sein. Erwartet: {expected}.git, gefunden: {remote or "nichts"}')
        return self.cfg.url

    def git_access(self):
        if run('git', '-C', str(self.root), 'ls-remote', 'origin', 'HEAD').returncode:
            raise Problem('Git kommt nicht an das Projekt. Bitte in diesem Ordner einmal „git fetch“ ausführen und anmelden.')
        author = run('git', '-C', str(self.root), 'config', 'user.email').stdout.strip()
        if not author:
            raise Problem('Git kennt deinen Namen und deine E-Mail-Adresse noch nicht (git config user.name und user.email).')
        return 'Lesen klappt, Name und E-Mail-Adresse sind gesetzt'

    def bot_access(self):
        from factory_source import registry
        self.cfg, self.bot = registry.open_source(self.root, self.cfg)
        return 'angemeldet'

    def bot_merge(self):
        if hasattr(self.bot, 'may_merge') and not self.bot.may_merge():
            raise Problem('Der Bot darf nicht in den Hauptbranch mergen. Den Bot mit der Rolle Maintainer anlegen.')
        return 'Rolle reicht zum Mergen' if hasattr(self.bot, 'may_merge') else 'für diese Quelle nicht prüfbar'

    def labels(self):
        missing = self.bot.missing_labels() if hasattr(self.bot, 'missing_labels') else []
        if missing:
            raise Problem(f'Es fehlen: {", ".join(missing)}. Die Factory-Einrichtung des Projekts legt sie an.')
        return 'vollständig' if hasattr(self.bot, 'missing_labels') else 'für diese Quelle nicht prüfbar'

    def person(self):
        from factory_source import common, registry
        try:
            user = registry.open_source_as_person(self.root, self.cfg)[1].user
        except common.AccessError as error:
            raise Problem(f'Bitte einmal die Klärungs-UI starten und den Zugang dort einrichten. ({error})') from None
        return user.get('username') or user.get('login')

    def engine(self):
        import factory_engine as engines
        import factory_models as models
        found = []
        for engine in models.providers(self.root, self.cfg.engine):
            name = engines.PROGRAMS[engine]
            if not shutil.which(name):
                raise Problem(f'Das Programm „{name}“ ist im Terminal nicht verfügbar.')
            if name == 'codex' and run('codex', 'login', 'status').returncode:
                raise Problem('Bitte einmal „codex login“ ausführen.')
            found.append((run(name, '--version').stdout.strip().splitlines() or [name])[-1])
        return ', '.join(found)

    def models(self):
        import factory_models as models
        engine = self.cfg.engine
        table = models.check(self.root, engine, engine)
        used = sorted({models.choose(self.root, engine, task, table).model for task in table['tasks']})
        due = models.review_due()
        return ', '.join(used) + (f'. Hinweis: {due}' if due else '')

    def sandbox(self):
        """The worker's own sandbox, tried without a worker."""
        import factory_engine as engines
        if self.cfg.engine != 'codex':
            return 'nur für Codex nötig'
        hosts = engines.hosts_of(self.cfg.url, self.cfg.repository or self.cfg.url)
        shared, _ = engines.git_folders(self.root)
        done = run('codex', 'sandbox', *engines.codex_access(self.root, hosts), '--', sys.executable, '-c', PROBE,
                   str(SKILL_SCRIPTS / 'analyst_source.py'), str(self.root), str(shared), OUTSIDE,
                   cwd=self.root, timeout=180)
        worked = set(done.stdout.split())
        hint = 'Meist hilft es, Codex zu aktualisieren (geprüft mit Version 0.180.0).'
        if 'outside' in worked:
            raise Problem(f'Ein Worker käme auch an fremde Server. Bitte noch keinen Starter laufen lassen. {hint}')
        if 'source' not in worked:
            raise Problem(f'Ein Worker erreicht {hosts[0]} nicht. {hint}')
        if 'git' not in worked:
            raise Problem(f'Ein Worker könnte nicht committen. {hint}')
        push = 'auch selbst pushen' if 'login' in worked else 'das Pushen übernimmt der Starter'
        return f'Worker erreichen nur {", ".join(hosts)} und können committen; {push}'

    def connections(self):
        """MCP servers of the personal configuration would also be open to every worker."""
        if self.cfg.engine != 'codex':
            return 'nur für Codex nötig'
        found = run('codex', 'mcp', 'list', '--json')
        try:
            names = [entry['name'] for entry in json.loads(found.stdout) if entry.get('enabled', True)]
        except (ValueError, KeyError, TypeError):
            raise Problem('Die Liste der MCP-Anbindungen war nicht lesbar. Bitte mit „codex mcp list“ selbst nachsehen.') from None
        if names:
            raise Problem(f'Worker könnten auch diese MCP-Anbindungen nutzen: {", ".join(names)}. '
                          'Bitte in ein eigenes Codex-Profil verschieben (azure-devops.md).')
        return 'keine'


# (title, method, may the following steps still run after a failure)
STEPS = (
    ('Projekt', 'project', False),
    ('Git-Zugang', 'git_access', True),
    ('KI-Programm', 'engine', True),
    ('Modelltabelle', 'models', True),
    ('MCP-Anbindungen für Worker', 'connections', True),
    ('Projektbot', 'bot_access', False),
    ('Merge durch den Bot', 'bot_merge', True),
    ('Phasenlabels', 'labels', True),
    ('Dein persönlicher Zugang', 'person', True),
    ('Grenzen der Worker', 'sandbox', True),
)


def check(root, say=print):
    """Run all steps; True if nothing is missing."""
    sys.path.insert(0, str(SKILL_SCRIPTS))
    from factory_source.common import AccessError
    checks, complete = Check(root), True
    for title, method, optional in STEPS:
        try:
            say(f'ok      {title}: {getattr(checks, method)()}')
        except (Problem, AccessError, ValueError) as error:
            complete = False
            say(f'FEHLT   {title}: {error}')
            if not optional:
                say('        Die weiteren Prüfungen folgen, sobald das behoben ist.')
                break
    return complete


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--project-root', type=Path, default=Path.cwd(), help='Ordner des Fachprojekts; ohne Angabe der aktuelle')
    args = parser.parse_args(argv)
    if sys.version_info < OLDEST_PYTHON:
        print(f'FEHLT   Python {".".join(map(str, OLDEST_PYTHON))} oder neuer; gefunden: {sys.version.split()[0]}')
        return 1
    print(f'ok      Python {sys.version.split()[0]}')
    complete = check(args.project_root.resolve())
    print('\nAlles bereit. Der Starter kann laufen.' if complete else '\nNoch nicht bereit. Bitte die Zeilen mit FEHLT beheben und erneut prüfen.')
    return 0 if complete else 1


if __name__ == '__main__':
    sys.exit(main())

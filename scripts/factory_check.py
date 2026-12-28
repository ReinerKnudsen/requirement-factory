#!/usr/bin/env python3
"""Prüft auf diesem Rechner, ob alles für den lokalen Starter (watch) bereit ist.

Aufruf im Ordner des Fachprojekts. Es startet keine KI und ändert nichts in der Quelle.
Beispiel für die Ausgabe:

    ok      Python 3.12
    FEHLT   KI-Programm: Bitte einmal „codex login“ ausführen.
    ok      Merge durch den Bot: Rolle reicht zum Mergen

Die Prüfungen stehen als Tabelle in STEPS. Jede ist eine Methode der Klasse Check: Sie gibt bei
Erfolg einen kurzen Text zurück und wirft sonst Problem mit einem Hinweis, was zu tun ist.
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
OUTSIDE = 'https://example.com'  # irgendein Server, der nicht auf der Liste eines Workers steht

# Läuft in der Sandbox eines Workers: versucht die nötigen Zugriffe und einen, der scheitern muss.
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
    """Etwas fehlt; der Text sagt, was zu tun ist."""


def run(*command, cwd=None, timeout=90):
    """Führt ein Programm aus; ein Start- oder Zeitfehler gilt als Exitcode 1.

    Args:
        *command (str): Programm mit Argumenten.
        cwd (Path | None): Arbeitsordner.
        timeout (int): Höchstdauer in Sekunden.

    Returns:
        CompletedProcess: Exitcode und Ausgabe.
    """
    try:
        return subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                              stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as error:
        return subprocess.CompletedProcess(command, 1, '', str(error))


class Check:
    """Führt die einzelnen Prüfungen aus und merkt sich, was spätere Schritte brauchen."""

    def __init__(self, root):
        """Beginnt ohne Bindung und ohne Bot; beides ermitteln die ersten Schritte.

        Args:
            root (Path): Wurzelordner des Fachprojekts.
        """
        self.root = root
        self.cfg = self.bot = None

    def project(self):
        """Prüft, dass der Ordner ein angebundenes und über HTTPS geklontes Git-Projekt ist.

        Returns:
            str: URL der Quelle.

        Raises:
            Problem: Wenn das nicht so ist.
        """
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
        """Prüft, dass Git den Server erreicht und Name und E-Mail-Adresse kennt.

        Returns:
            str: Bestätigung.

        Raises:
            Problem: Wenn Anmeldung oder Angaben fehlen.
        """
        if run('git', '-C', str(self.root), 'ls-remote', 'origin', 'HEAD').returncode:
            raise Problem('Git kommt nicht an das Projekt. Bitte in diesem Ordner einmal „git fetch“ ausführen und anmelden.')
        author = run('git', '-C', str(self.root), 'config', 'user.email').stdout.strip()
        if not author:
            raise Problem('Git kennt deinen Namen und deine E-Mail-Adresse noch nicht (git config user.name und user.email).')
        return 'Lesen klappt, Name und E-Mail-Adresse sind gesetzt'

    def bot_access(self):
        """Meldet sich als Projektbot an.

        Returns:
            str: Bestätigung.
        """
        from factory_source import registry
        self.cfg, self.bot = registry.open_source(self.root, self.cfg)
        return 'angemeldet'

    def bot_merge(self):
        """Prüft, dass der Bot in den Hauptbranch mergen darf.

        Returns:
            str: Bestätigung.

        Raises:
            Problem: Wenn seine Rolle nicht reicht.
        """
        if hasattr(self.bot, 'may_merge') and not self.bot.may_merge():
            raise Problem('Der Bot darf nicht in den Hauptbranch mergen. Den Bot mit der Rolle Maintainer anlegen.')
        return 'Rolle reicht zum Mergen' if hasattr(self.bot, 'may_merge') else 'für diese Quelle nicht prüfbar'

    def labels(self):
        """Prüft, dass alle Phasenlabels angelegt sind.

        Returns:
            str: Bestätigung.

        Raises:
            Problem: Wenn Labels fehlen.
        """
        missing = self.bot.missing_labels() if hasattr(self.bot, 'missing_labels') else []
        if missing:
            raise Problem(f'Es fehlen: {", ".join(missing)}. Die Factory-Einrichtung des Projekts legt sie an.')
        return 'vollständig' if hasattr(self.bot, 'missing_labels') else 'für diese Quelle nicht prüfbar'

    def person(self):
        """Prüft den persönlichen Zugang des RE; daraus ergibt sich, wessen Issues watch bearbeitet.

        Returns:
            str: Benutzername.

        Raises:
            Problem: Wenn der Zugang fehlt.
        """
        from factory_source import common, registry
        try:
            user = registry.open_source_as_person(self.root, self.cfg)[1].user
        except common.AccessError as error:
            raise Problem(f'Bitte einmal die Klärungs-UI starten und den Zugang dort einrichten. ({error})') from None
        return user.get('username') or user.get('login')

    def engine(self):
        """Prüft, dass die Programme aller verwendeten KIs installiert sind und Codex angemeldet ist.

        Returns:
            str: Versionen der Programme.

        Raises:
            Problem: Wenn ein Programm oder die Anmeldung bei Codex fehlt.
        """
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
        """Prüft die Modelltabelle.

        Returns:
            str: Verwendete Modelle und gegebenenfalls ein Hinweis, dass die Tabelle geprüft werden sollte.

        Raises:
            ValueError: Wenn die Tabelle Lücken hat oder ein Anbieter nicht erlaubt ist.
        """
        import factory_models as models
        engine = self.cfg.engine
        table = models.check(self.root, engine, engine)
        used = sorted({models.choose(self.root, engine, task, table).model for task in table['tasks']})
        due = models.review_due()
        return ', '.join(used) + (f'. Hinweis: {due}' if due else '')

    def sandbox(self):
        """Probiert die Sandbox eines Codex-Workers aus, ohne einen Worker zu starten.

        Returns:
            str: Was Worker erreichen und dürfen.

        Raises:
            Problem: Wenn ein nötiger Zugriff scheitert oder ein verbotener gelingt.
        """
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
        """Prüft, dass keine persönlichen MCP-Anbindungen für Worker offenstehen.

        Returns:
            str: "keine" oder der Hinweis, dass die Prüfung nur für Codex nötig ist.

        Raises:
            Problem: Wenn Anbindungen aktiv sind oder die Liste nicht lesbar ist.
        """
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


# (Titel, Methode, dürfen die weiteren Schritte nach einem Fehler noch laufen)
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
    """Führt alle Prüfungen der Reihe nach aus.

    Args:
        root (Path): Wurzelordner des Fachprojekts.
        say (Callable): Ausgabe je Zeile; ohne Angabe print.

    Returns:
        bool: True, wenn nichts fehlt.
    """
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
    """Wertet die Kommandozeile aus, prüft und nennt das Ergebnis.

    Args:
        argv (list[str] | None): Argumente der Kommandozeile; None bedeutet: die echten aus sys.argv.

    Returns:
        int: Exitcode: 0, wenn alles bereit ist, sonst 1.
    """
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

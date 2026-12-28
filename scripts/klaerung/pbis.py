"""Liest PBIs, Fachmodelle und UI-Entwürfe aus Git, ohne die Arbeitskopie zu berühren.

Solange der Requirements Designer arbeitet, liegen sie auf dem Branch <engine>/re-design-<issue>-...;
nach der Annahme liegen sie auf dem Hauptbranch. Weil über Git und nicht über die API der Quelle
gelesen wird, braucht der persönliche Token des RE keinen Zugriff auf den Code.
"""
from __future__ import annotations

import io
import os
from pathlib import Path
import re
import subprocess
import tarfile
import threading
import time

from factory_source.common import UI_DESIGN, AccessError, git_check

from .dialog import FINISHED_PHASES
from .entries import collect

# Alle übrigen Markdown-Dateien gehören zum Fachwissen: Domänenmodell, Objektmodell, Register.
NO_MODELS = ('pbis/', 'freigaben/', 'ui-design/', '.', 'AGENTS.md', 'CLAUDE.md', 'factory.md')
FETCH_SECONDS = 60   # höchstens so oft nach neuen Commits sehen
FETCH_TIMEOUT = 20


# Die Seiten eines UI-Entwurfs (ui-designer.md); die jüngste Stufe steht vorn.
PROTOTYPE = 'prototyp.html'
UI_TITLES = {PROTOTYPE: 'Prototyp', 'ablauf.html': 'Ablauf und Skizzen'}
UI_PAGE = re.compile(r'\w[\w.-]*\.html')


def ui_folder(ref):
    """Nennt den Ordner des UI-Entwurfs.

    Args:
        ref (int): Nummer des Feature-Issues.

    Returns:
        str: Zum Beispiel "ui-design/entwuerfe/feature-2/".
    """
    return f'ui-design/entwuerfe/feature-{ref}/'


class PbiReader:
    """Liest die Unterlagen eines Fachprojekts aus Git."""

    def __init__(self, root):
        """Merkt sich den Ordner; gelesen wird erst bei Bedarf.

        Args:
            root (Path): Wurzelordner des Fachprojekts.
        """
        self.root = Path(root)
        self.lock = threading.Lock()
        self.fetched_at = None
        self.fetch_failed = False
        self.known_entries = {}  # Feature -> (gelesene Commits, Kennungen)

    def read(self, ref, phase):
        """Liest die PBI-Ablage eines Features, PBIs zuerst.

        Args:
            ref (int): Nummer des Feature-Issues.
            phase (str | None): RE-Phase des Features; sie bestimmt, wo zuerst gesucht wird.

        Returns:
            dict: files (leer, wenn es noch keine gibt), commit, date, branch, accepted und outdated.
        """
        with self.lock:
            self._fetch()
        for branch in self._branches(ref, phase):
            names = self._names(branch, ref)
            if names:
                commit, date = self._git('log', '-1', '--format=%H %cI', branch).split()
                return {'files': [self._file(branch, name) for name in names], 'commit': commit, 'date': date,
                        'branch': branch.removeprefix('origin/'), 'accepted': 're-design-' not in branch,
                        'outdated': self.fetch_failed}
        return {'files': [], 'commit': None, 'outdated': self.fetch_failed}

    def ui(self, ref, phase):
        """Listet die Seiten des UI-Entwurfs auf, den Prototyp zuerst.

        Args:
            ref (int): Nummer des Feature-Issues.
            phase (str | None): RE-Phase des Features; sie bestimmt, wo zuerst gesucht wird.

        Returns:
            dict: files, commit, date, accepted, prototype und outdated.
        """
        with self.lock:
            self._fetch()
        drafts = self._newest(f're-ui-{ref}-*')
        for branch in drafts + self._default() if phase == UI_DESIGN else self._default() + drafts:
            found = git_check(self.root, 'ls-tree', '-z', '--name-only', branch, ui_folder(ref))
            names = [n.rsplit('/', 1)[-1] for n in found.stdout.split('\0') if UI_PAGE.fullmatch(n.rsplit('/', 1)[-1])]
            if names:
                commit, date = self._git('log', '-1', '--format=%H %cI', branch, '--', ui_folder(ref)).split()
                names.sort(key=lambda n: (list(UI_TITLES).index(n) if n in UI_TITLES else len(UI_TITLES), n))
                return {'files': [{'name': n, 'title': UI_TITLES.get(n, n.removesuffix('.html'))} for n in names],
                        'commit': commit, 'date': date, 'accepted': 're-ui-' not in branch,
                        'prototype': names[0] == PROTOTYPE, 'outdated': self.fetch_failed}
        return {'files': [], 'commit': None, 'prototype': False, 'outdated': self.fetch_failed}

    def ui_page(self, ref, commit, name):
        """Liest eine Seite eines Entwurfs genau so, wie sie in diesem Commit war.

        Args:
            ref (int): Nummer des Feature-Issues.
            commit (str): Commit, in dem gelesen wird.
            name (str): Dateiname.

        Returns:
            str: HTML der Seite.
        """
        return self._git('show', f'{commit}:{ui_folder(ref)}{name}')

    def entries(self, ref, phase):
        """Ermittelt, wofür die Kennungen in den Texten dieses Features stehen.

        Eine Kennung kann im Feature selbst festgelegt sein, in den Fachmodellen oder in einem anderen
        Feature, auch wenn dessen Ausarbeitung noch nicht angenommen ist. Es gewinnt die Fassung, mit der
        dieses Feature arbeitet. Neu gelesen wird nur, wenn es neue Commits gibt.

        Args:
            ref (int): Nummer des Feature-Issues.
            phase (str | None): RE-Phase des Features; sie bestimmt, wo zuerst gesucht wird.

        Returns:
            dict[str, dict]: Je Kennung text, file und ref.
        """
        with self.lock:
            self._fetch()
        default = self._default()
        drafts = self._newest(f're-feature-{ref}-*')[:1]
        own = self._commits(self._branches(ref, phase))
        models = self._commits(default + drafts if phase in FINISHED_PHASES else drafts + default)
        others = self._commits(default)
        elaborations = self._elaborations()
        state = (own, models, others, elaborations)
        if self.known_entries.get(ref, (None,))[0] != state:
            self.known_entries[ref] = (state, collect(
                [f for commit in own for f in self._texts(commit, f'pbis/feature-{ref}/')]
                + [f for commit in models for f in self._models_on(commit).items()]
                + [f for commit in others for f in self._texts(commit, 'pbis/')]
                + [f for feature, commit in elaborations.items() for f in self._texts(commit, f'pbis/feature-{feature}/')]))
        return self.known_entries[ref][1]

    def _elaborations(self):
        """Findet die neueste Ausarbeitung jedes Features.

        Returns:
            dict[str, str]: Nummer des Features und Commit.
        """
        newest = {}
        for branch in self._newest('re-design-*'):
            newest.setdefault(branch.split('re-design-')[1].split('-')[0], branch)
        return {feature: commit for feature, branch in newest.items() for commit in self._commits([branch])}

    def _commits(self, branches):
        """Übersetzt Branches in Commits; fehlende und doppelte fallen weg.

        Args:
            branches (Iterable[str]): Namen der Branches.

        Returns:
            list[str]: Die Commits.
        """
        found = (git_check(self.root, 'rev-parse', '--verify', '--quiet', f'{b}^{{commit}}').stdout.strip() for b in branches)
        return list(dict.fromkeys(filter(None, found)))

    def _texts(self, commit, folder):
        """Liest alle Markdown-Dateien eines Ordners mit einem einzigen Git-Aufruf.

        Args:
            commit (str): Commit, in dem gelesen wird.
            folder (str): Pfad des Ordners.

        Returns:
            list[tuple[str, str]]: Pfad und Text.
        """
        done = subprocess.run(['git', '-C', str(self.root), 'archive', '--format=tar', commit, folder], capture_output=True)
        if done.returncode:
            return []  # diesen Ordner gibt es in dem Commit nicht
        with tarfile.open(fileobj=io.BytesIO(done.stdout)) as archive:
            return [(f.name, archive.extractfile(f).read().decode()) for f in archive if f.isfile() and f.name.endswith('.md')]

    def models(self):
        """Liest die Fachmodelle vom Hauptbranch.

        Returns:
            dict[str, str]: Pfad und Text.
        """
        with self.lock:
            self._fetch()
        return next(filter(None, map(self._models_on, self._default())), {})

    def model_drafts(self, ref):
        """Liest die Entwürfe des Analysten zu den Fachmodellen, soweit sie vom Hauptbranch abweichen.

        Args:
            ref (int): Nummer des Feature-Issues.

        Returns:
            dict[str, str]: Pfad und Text.
        """
        accepted = self.models()
        branches = self._newest(f're-feature-{ref}-*')
        drafts = self._models_on(branches[0]) if branches else {}
        return {name: text for name, text in drafts.items() if text != accepted.get(name)}

    def _models_on(self, branch):
        """Liest alle Fachmodelle eines Branches.

        Args:
            branch (str): Branch oder Commit.

        Returns:
            dict[str, str]: Pfad und Text.
        """
        found = git_check(self.root, 'ls-tree', '-r', '-z', '--name-only', branch)
        names = [n for n in found.stdout.split('\0') if n.endswith('.md') and not n.startswith(NO_MODELS)]
        return {name: self._git('show', f'{branch}:{name}') for name in names}

    def _fetch(self):
        """Holt neue Commits vom Server, höchstens einmal je FETCH_SECONDS.

        Gelingt das nicht, wird mit dem vorhandenen Stand weitergearbeitet und fetch_failed gesetzt.
        """
        if self.fetched_at is not None and time.monotonic() - self.fetched_at < FETCH_SECONDS:
            return
        try:
            # Eine neue Sitzung hat kein Terminal; Git und SSH scheitern dann, statt nach einem Passwort zu fragen.
            done = subprocess.run(['git', '-C', str(self.root), 'fetch', '--quiet', '--no-tags', 'origin'],
                                  stdin=subprocess.DEVNULL, capture_output=True, timeout=FETCH_TIMEOUT,
                                  start_new_session=True, env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'})
            self.fetch_failed = done.returncode != 0
        except subprocess.TimeoutExpired:
            self.fetch_failed = True
        self.fetched_at = time.monotonic()

    def _branches(self, ref, phase):
        """Nennt die Branches, in denen gesucht wird, der beste zuerst.

        Args:
            ref (int): Nummer des Feature-Issues.
            phase (str | None): RE-Phase des Features; sie bestimmt, wo zuerst gesucht wird.

        Returns:
            list[str]: Namen der Branches.
        """
        design = self._newest(f're-design-{ref}-*')
        return self._default() + design if phase in FINISHED_PHASES else design + self._default()

    def _newest(self, pattern):
        """Sucht Remote-Branches nach einem Muster, die neuesten zuerst.

        Args:
            pattern (str): Namensmuster hinter der KI, zum Beispiel "re-design-12-*".

        Returns:
            list[str]: Namen der Branches.
        """
        return self._git('for-each-ref', '--sort=-committerdate', '--format=%(refname:lstrip=2)',
                         f'refs/remotes/origin/*/{pattern}').split()

    def _default(self):
        """Nennt den Hauptbranch; kennt Git ihn nicht, die üblichen Namen.

        Returns:
            list[str]: Namen der Branches.
        """
        head = git_check(self.root, 'symbolic-ref', '--short', 'refs/remotes/origin/HEAD').stdout.strip()
        return [head] if head else ['origin/main', 'origin/master']

    def _names(self, branch, ref):
        """Listet die Markdown-Dateien der PBI-Ablage auf, PBIs zuerst.

        Args:
            branch (str): Branch oder Commit.
            ref (int): Nummer des Feature-Issues.

        Returns:
            list[str]: Pfade.
        """
        found = git_check(self.root, 'ls-tree', '-z', '--name-only', branch, f'pbis/feature-{ref}/')
        names = [n for n in found.stdout.split('\0') if n.endswith('.md')]
        return sorted(names, key=lambda n: (not Path(n).name.startswith('PBI-'), n))

    def _file(self, branch, name):
        """Liest eine Datei und trennt den Titel vom Text.

        Args:
            branch (str): Branch oder Commit.
            name (str): Pfad der Datei.

        Returns:
            dict: name, title und text.
        """
        text = self._git('show', f'{branch}:{name}').strip()
        first, _, rest = text.partition('\n')
        titled = first.startswith('# ')
        return {'name': Path(name).name, 'title': first[2:].strip() if titled else Path(name).stem,
                'text': (rest if titled else text).strip()}

    def _git(self, *args):
        """Führt einen Git-Befehl aus.

        Args:
            *args (str): Git-Befehl mit Argumenten.

        Returns:
            str: Ausgabe des Befehls.

        Raises:
            AccessError: Wenn Git einen Fehler meldet.
        """
        done = git_check(self.root, *args)
        if done.returncode:
            raise AccessError('Die PBIs oder der UI-Entwurf lassen sich nicht aus Git lesen.')
        return done.stdout

"""Reads PBIs, domain models and UI drafts from Git, without touching the working copy.

While the Requirements Designer works, they are on the branch <engine>/re-design-<issue>-...;
after the RE accepted them, they are on the default branch. Reading through Git instead of the
source's API means that the RE's personal token needs no access to the code.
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

# Everything else in Markdown belongs to the product knowledge: domain model, object model, registers.
NO_MODELS = ('pbis/', 'freigaben/', 'ui-design/', '.', 'AGENTS.md', 'CLAUDE.md', 'factory.md')
FETCH_SECONDS = 60   # look for new commits at most this often
FETCH_TIMEOUT = 20


# The pages of a UI draft (ui-designer.md); the most recent stage comes first.
PROTOTYPE = 'prototyp.html'
UI_TITLES = {PROTOTYPE: 'Prototyp', 'ablauf.html': 'Ablauf und Skizzen'}
UI_PAGE = re.compile(r'\w[\w.-]*\.html')


def ui_folder(ref):
    return f'ui-design/entwuerfe/feature-{ref}/'


class PbiReader:
    def __init__(self, root):
        self.root = Path(root)
        self.lock = threading.Lock()
        self.fetched_at = None
        self.fetch_failed = False
        self.known_entries = {}  # feature -> (commits read, entries)

    def read(self, ref, phase):
        """The files of pbis/feature-<ref>/, PBIs first; `files` is empty when there are none yet."""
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
        """The pages of the UI draft, prototype first: {files: [{name, title}], commit, date, accepted, prototype}."""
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
        """The HTML of one page of a draft, exactly as it was in this commit."""
        return self._git('show', f'{commit}:{ui_folder(ref)}{name}')

    def entries(self, ref, phase):
        """What the ids in the texts of this feature stand for: {id: {text, file, ref}}.

        An id may be defined in the feature itself, in the models, or in another feature, also in
        one whose elaboration is not accepted yet. The version this feature works with wins.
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
        """{feature: commit} of the newest elaboration of every feature."""
        newest = {}
        for branch in self._newest('re-design-*'):
            newest.setdefault(branch.split('re-design-')[1].split('-')[0], branch)
        return {feature: commit for feature, branch in newest.items() for commit in self._commits([branch])}

    def _commits(self, branches):
        """The commits of those branches that exist, each once."""
        found = (git_check(self.root, 'rev-parse', '--verify', '--quiet', f'{b}^{{commit}}').stdout.strip() for b in branches)
        return list(dict.fromkeys(filter(None, found)))

    def _texts(self, commit, folder):
        """(path, text) of all Markdown files below a folder; one Git call, however many files there are."""
        done = subprocess.run(['git', '-C', str(self.root), 'archive', '--format=tar', commit, folder], capture_output=True)
        if done.returncode:
            return []  # no such folder in this commit
        with tarfile.open(fileobj=io.BytesIO(done.stdout)) as archive:
            return [(f.name, archive.extractfile(f).read().decode()) for f in archive if f.isfile() and f.name.endswith('.md')]

    def models(self):
        """{path: text} of the domain models on the default branch."""
        with self.lock:
            self._fetch()
        return next(filter(None, map(self._models_on, self._default())), {})

    def model_drafts(self, ref):
        """The domain models as the Analyst has drafted them for this feature, where they differ from the default branch."""
        accepted = self.models()
        branches = self._newest(f're-feature-{ref}-*')
        drafts = self._models_on(branches[0]) if branches else {}
        return {name: text for name, text in drafts.items() if text != accepted.get(name)}

    def _models_on(self, branch):
        found = git_check(self.root, 'ls-tree', '-r', '-z', '--name-only', branch)
        names = [n for n in found.stdout.split('\0') if n.endswith('.md') and not n.startswith(NO_MODELS)]
        return {name: self._git('show', f'{branch}:{name}') for name in names}

    def _fetch(self):
        if self.fetched_at is not None and time.monotonic() - self.fetched_at < FETCH_SECONDS:
            return
        try:
            # A new session has no terminal, so Git and SSH fail instead of asking for a password.
            done = subprocess.run(['git', '-C', str(self.root), 'fetch', '--quiet', '--no-tags', 'origin'],
                                  stdin=subprocess.DEVNULL, capture_output=True, timeout=FETCH_TIMEOUT,
                                  start_new_session=True, env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'})
            self.fetch_failed = done.returncode != 0
        except subprocess.TimeoutExpired:
            self.fetch_failed = True
        self.fetched_at = time.monotonic()

    def _branches(self, ref, phase):
        """Where to look, best place first."""
        design = self._newest(f're-design-{ref}-*')
        return self._default() + design if phase in FINISHED_PHASES else design + self._default()

    def _newest(self, pattern):
        return self._git('for-each-ref', '--sort=-committerdate', '--format=%(refname:lstrip=2)',
                         f'refs/remotes/origin/*/{pattern}').split()

    def _default(self):
        head = git_check(self.root, 'symbolic-ref', '--short', 'refs/remotes/origin/HEAD').stdout.strip()
        return [head] if head else ['origin/main', 'origin/master']

    def _names(self, branch, ref):
        found = git_check(self.root, 'ls-tree', '-z', '--name-only', branch, f'pbis/feature-{ref}/')
        names = [n for n in found.stdout.split('\0') if n.endswith('.md')]
        return sorted(names, key=lambda n: (not Path(n).name.startswith('PBI-'), n))

    def _file(self, branch, name):
        text = self._git('show', f'{branch}:{name}').strip()
        first, _, rest = text.partition('\n')
        titled = first.startswith('# ')
        return {'name': Path(name).name, 'title': first[2:].strip() if titled else Path(name).stem,
                'text': (rest if titled else text).strip()}

    def _git(self, *args):
        done = git_check(self.root, *args)
        if done.returncode:
            raise AccessError('Die PBIs oder der UI-Entwurf lassen sich nicht aus Git lesen.')
        return done.stdout

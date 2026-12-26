"""Reads PBIs and domain models from Git, without touching the working copy.

While the Requirements Designer works, they are on the branch <engine>/re-design-<issue>-...;
after the RE accepted them, they are on the default branch. Reading through Git instead of the
source's API means that the RE's personal token needs no access to the code.
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import threading
import time

from factory_source.common import AccessError, git_check

from .dialog import FINISHED_PHASES

# Everything else in Markdown belongs to the product knowledge: domain model, object model, registers.
NO_MODELS = ('pbis/', 'freigaben/', 'ui-design/', '.', 'AGENTS.md', 'CLAUDE.md', 'factory.md')
FETCH_SECONDS = 60   # look for new commits at most this often
FETCH_TIMEOUT = 20


class PbiReader:
    def __init__(self, root):
        self.root = Path(root)
        self.lock = threading.Lock()
        self.fetched_at = None
        self.fetch_failed = False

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
            raise AccessError('Die PBIs lassen sich nicht aus Git lesen.')
        return done.stdout

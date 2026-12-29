"""Setup check: every missing piece is named together with what to do."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import factory_check as c

sys.path.insert(0, str(c.SKILL_SCRIPTS))
from factory_source import registry
from factory_source.common import PHASE_LABELS
from factory_source.gitlab import GitLabConnector

URL = 'https://gitlab.example.test/team/shop'


class CheckTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.git('init', '-q', '-b', 'main')
        self.git('remote', 'add', 'origin', URL + '.git')
        self.git('config', 'user.email', 're@example.test')
        (self.root / 'factory-source.json').write_text(json.dumps({'version': 1, 'connector': 'gitlab', 'url': URL, 'engine': 'codex'}))
        self.bot = SimpleNamespace(may_merge=lambda: True, missing_labels=lambda: [])
        self.answers = {'sandbox': 'source\ngit\nlogin\n', 'mcp': '[]'}

    def git(self, *args):
        subprocess.run(['git', '-C', str(self.root), *args], check=True, capture_output=True)

    def lines(self, **options):
        real = c.run

        def run(*command, **kwargs):
            if command[0] == 'codex':
                return subprocess.CompletedProcess(command, 0, self.answers.get(command[1], 'codex-cli 1.0'), '')
            if 'ls-remote' in command:
                return subprocess.CompletedProcess(command, 0, '', '')
            return real(*command, **kwargs)

        person = SimpleNamespace(user={'username': 'anna'})
        said = []
        with (patch.object(c, 'run', run), patch.object(c.shutil, 'which', lambda name: name),
              patch.object(registry, 'open_source', lambda root, cfg: (cfg, self.bot)),
              patch.object(registry, 'open_source_as_person', lambda root, cfg: (cfg, person))):
            complete = c.check(self.root, said.append, **options)
        return complete, '\n'.join(said)

    def test_complete_setup(self):
        complete, text = self.lines()
        self.assertTrue(complete, text)
        self.assertIn('Dein persönlicher Zugang: anna', text)
        self.assertIn('Worker erreichen nur gitlab.example.test', text)

    def test_a_real_run_only_after_everything_else_is_fine(self):
        worked = {'type': 'item.completed', 'item': {'type': 'command_execution', 'command': 'python3 analyst_source.py check', 'exit_code': 0}}
        refused = {'type': 'error', 'message': 'model not available'}
        for events, complete, expected in (([worked], True, 'Echter Lauf je Modell: gpt-'), ([], False, 'Bothelfer aber nicht')):
            self.answers['exec'] = '\n'.join(map(json.dumps, events))
            done, text = self.lines(with_ai=True)
            self.assertEqual(done, complete, text)
            self.assertIn(expected, text)
        self.assertEqual(c.failure([worked, refused]), 'model not available')
        self.assertNotIn('Echter Lauf je Modell', self.lines()[1])
        self.answers['sandbox'] = 'git\n'
        self.assertIn('folgt, sobald', self.lines(with_ai=True)[1])

    def test_ssh_clone_stops_with_the_expected_address(self):
        self.git('remote', 'set-url', 'origin', 'git@gitlab.example.test:team/shop.git')
        complete, text = self.lines()
        self.assertFalse(complete)
        self.assertIn(URL + '.git', text)
        self.assertNotIn('Projektbot', text)

    def test_missing_pieces_are_all_named(self):
        self.bot = SimpleNamespace(may_merge=lambda: False, missing_labels=lambda: ['RE-QS'])
        self.answers['mcp'] = json.dumps([{'name': 'devops', 'enabled': True}])
        complete, text = self.lines()
        self.assertFalse(complete)
        for part in ('Rolle Maintainer', 'RE-QS', 'devops'):
            self.assertIn(part, text)

    def test_open_or_closed_sandbox_is_refused(self):
        for output, expected in (('source\ngit\noutside\n', 'fremde Server'), ('git\n', 'erreicht gitlab'),
                                 ('source\n', 'nicht committen')):
            self.answers['sandbox'] = output
            complete, text = self.lines()
            self.assertFalse(complete)
            self.assertIn(expected, text)


class GitLabRightsTests(unittest.TestCase):
    def bot(self, branch, labels=()):
        answers = {'user': {'bot': True, 'username': 'project_7_bot_x'},
                   'projects/team%2Fshop': {'id': 7, 'path_with_namespace': 'team/shop', 'web_url': URL, 'default_branch': 'main'},
                   'projects/7/repository/branches/main': branch}

        def call(method, endpoint, payload=None):
            return [{'name': n} for n in labels] if '/labels' in endpoint else answers[endpoint]
        return GitLabConnector(URL, 'synthetic', call)

    def test_merge_right_follows_the_branch_protection(self):
        locked = {'protected': True, 'can_push': False, 'developers_can_merge': False}
        self.assertFalse(self.bot(locked).may_merge())
        for change in ({'can_push': True}, {'developers_can_merge': True}, {'protected': False}):
            self.assertTrue(self.bot({**locked, **change}).may_merge())

    def test_missing_labels(self):
        self.assertEqual(self.bot({}, [n for n in PHASE_LABELS if n != 'RE-QS']).missing_labels(), ['RE-QS'])

    def test_the_setup_skill_names_every_label(self):
        text = (Path(__file__).resolve().parents[1] / '.agents/skills/initialize-factory/SKILL.md').read_text(encoding='utf-8')
        for name, (color, _) in PHASE_LABELS.items():
            self.assertIn(f'| `{name}` | `#{color}` |', text)


if __name__ == '__main__':
    unittest.main()

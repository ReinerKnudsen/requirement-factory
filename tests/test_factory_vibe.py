"""Mistral Vibe als Worker: Einstellungen, Rechte und die Übersetzung seiner Ausgabe; ohne echten Aufruf der KI."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import factory_engine as e
import factory_models as m
import factory_usage as u
import factory_vibe as v

CHOICE = m.Choice('hard', 'mistral-large-4-0', 'max', 'weil', engine='mistral')


def options(command, name):
    return [command[i + 1] for i, part in enumerate(command) if part == name]


class Commands(unittest.TestCase):
    def test_worker_edits_and_has_a_narrow_shell(self):
        command = e.command('mistral', Path('/w'), [Path('/factory')], choice=CHOICE)
        self.assertEqual(options(command, '--thinking'), ['high'])  # Mistral knows no xhigh or max
        self.assertEqual(options(command, '--commands')[0].split(',')[:2], ['python3', 'git'])
        self.assertNotIn('web_fetch', options(command, '--tools')[0])
        self.assertIn('--trust', command)

    def test_chat_cannot_change_or_run_anything(self):
        command = e.chat_command('mistral', 'abc', CHOICE)
        self.assertEqual(options(command, '--tools'), ['read_file,bash'])
        self.assertNotIn('python3', options(command, '--commands')[0])
        self.assertEqual(options(command, '--resume'), ['abc'])

    def test_the_junior_gets_no_tool(self):
        command = e.text_command('mistral', CHOICE)
        self.assertNotIn('--tools', command)
        self.assertIn('--disabled-tools', v.arguments(mock.Mock(thinking=None, tools='', trust=False, add_dir=[],
                                                              resume=None), Path('/r')))


class Settings(unittest.TestCase):
    def test_config_is_valid_and_sends_nothing_extra(self):
        config = tomllib.loads(v.config('mistral-large-4-0', ['git']))
        self.assertEqual(config['active_model'], 'mistral-large-4-0')
        for switch in ('enable_telemetry', 'enable_mcp', 'enable_connectors', 'enable_auto_update'):
            self.assertFalse(config[switch])
        self.assertEqual(config['tools']['bash'], {'permission': 'ask', 'allowlist': ['git']})

    def test_a_vibe_folder_in_the_project_stops_the_worker(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertFalse(v.project_settings(folder))
            (Path(folder) / '.vibe').mkdir()
            self.assertTrue(v.project_settings(folder))


class Result(unittest.TestCase):
    def test_tokens_reach_the_usage_record(self):
        export = {'usage': {'input_tokens': 1000, 'cached_input_tokens': 400, 'output_tokens': 50, 'total_tokens': 1050}}
        usage = u.read(json.dumps(v.result_line(export, 'mistral-large-4-0', 's1', 'Fertig', 0)))
        self.assertEqual((usage.input_tokens, usage.cached_tokens, usage.output_tokens), (1000, 400, 50))
        self.assertIsNone(usage.cost_usd)  # computed from the model table, which knows the cache price

    def test_the_wrapper_ends_the_output_with_the_result(self):
        events = [{'type': 'message', 'role': 'assistant', 'sessionId': 's1',
                   'content': [{'type': 'text', 'text': 'Fertig'}]}]
        fake = f'#!{sys.executable}\nprint({json.dumps(json.dumps(events[0]))})\n'
        with tempfile.TemporaryDirectory() as folder:
            program = Path(folder) / 'vibe'
            program.write_text(fake)
            program.chmod(0o755)
            run = subprocess.run(
                [sys.executable, '-c', 'import sys, factory_vibe as v; from pathlib import Path; '
                 f'v.HOMES = Path({str(Path(folder) / "homes")!r}); sys.exit(v.main(["--kind", "chat"]))'],
                capture_output=True, text=True, cwd=folder,
                env={'PATH': f'{folder}:/usr/bin:/bin', 'PYTHONPATH': str(SCRIPTS)})
        lines = [json.loads(line) for line in run.stdout.splitlines()]
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual((lines[0]['subtype'], lines[0]['session_id']), ('init', 's1'))
        self.assertEqual((lines[-1]['type'], lines[-1]['result'], lines[-1]['is_error']), ('result', 'Fertig', False))


class PerTask(unittest.TestCase):
    def project(self, override):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        (Path(folder.name) / m.OVERRIDE).write_text(json.dumps(override))
        return Path(folder.name)

    def test_one_task_may_use_mistral(self):
        root = self.project({'providers': ['claude', 'mistral'], 'tasks': {'junior': {'provider': 'mistral'}}})
        m.check(root, 'claude', 'claude')
        self.assertEqual(m.choose(root, 'claude', 'junior').engine, 'mistral')
        self.assertEqual(m.choose(root, 'claude', 'design').engine, 'claude')
        self.assertEqual(m.providers(root, 'claude'), ['claude', 'mistral'])

    def test_a_task_provider_must_be_allowed(self):
        root = self.project({'tasks': {'junior': {'provider': 'mistral'}}})
        with self.assertRaisesRegex(ValueError, 'mistral'):
            m.check(root, 'claude', 'claude')


if __name__ == '__main__':
    unittest.main()

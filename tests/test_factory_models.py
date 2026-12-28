"""The model table: every task has a model, and a project only gets the providers it allowed."""
from datetime import date
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import factory_dispatch as d
import factory_engine as e
import factory_models as m
import factory_usage as u


class TableTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)

    def own(self,**values):
        (self.root/m.OVERRIDE).write_text(json.dumps(values),encoding='utf-8')

    def test_every_task_has_a_released_model_with_a_price(self):
        for engine in e.ENGINES:
            table=m.check(self.root,engine,engine)
            for task in table['tasks']:
                self.assertTrue(m.choose(self.root,engine,task,table).price,(engine,task))

    def test_every_mode_of_the_dispatcher_is_in_the_table(self):
        self.assertEqual(set(m.load(self.root)['tasks']),set(d.MODES)|{'junior','integrate','chat'})

    def test_only_the_first_elaboration_and_the_integrator_are_hard(self):
        tasks=m.load(self.root)['tasks']
        self.assertEqual({name for name,task in tasks.items() if task['level']=='hard'},{'design','integrate'})

    def test_a_project_adjusts_single_tasks_and_levels(self):
        self.own(tasks={'junior':{'level':'simple'}},levels={'claude':{'hard':{'model':'claude-sonnet-5-6','effort':'max'}}})
        self.assertEqual(m.choose(self.root,'claude','junior').level,'simple')
        self.assertEqual(m.choose(self.root,'claude','design').effort,'max')

    def test_another_provider_only_if_the_project_allows_it(self):
        with self.assertRaises(ValueError):m.check(self.root,'codex','claude')
        self.own(providers=['claude','codex'])
        m.check(self.root,'codex','claude')

    def test_typos_and_unreleased_models_are_refused(self):
        for values in ({'task':{}},{'tasks':{'desing':{}}},{'levels':{'claude':{'hard':{'model':'x','effort':'high'}}}},
                       {'levels':{'claude':{'hard':{'model':'claude-opus-5-6','effort':'huge'}}}}):
            self.own(**values)
            with self.assertRaises(ValueError,msg=values):m.check(self.root,'claude','claude')

    def test_reminder_after_a_quarter(self):
        self.assertEqual(m.review_due(date(2027,3,1)),'')
        self.assertIn('27.12.2026',m.review_due(date(2027,4,1)))

    def test_commands_name_model_and_effort(self):
        choice=m.choose(self.root,'claude','design')
        args=e.command('claude',self.root,choice=choice)
        self.assertEqual(args[args.index('--model')+1:][:5],['claude-opus-5-6','--effort','high','--fallback-model','claude-opus-5-5'])
        for command in (e.chat_command('codex','t',m.choose(self.root,'codex','chat')),
                        e.text_command('codex',m.choose(self.root,'codex','junior'))):
            self.assertIn('gpt-6.2-sol',command)

    def test_codex_cost_comes_from_the_table(self):
        log=json.dumps({'type':'turn.completed','usage':{'input_tokens':1_000_000,'cached_input_tokens':0,'output_tokens':100_000}})
        run=u.Run(self.root,'design',(13,),m.choose(self.root,'codex','design'))
        row=u.entry(run,run_id='a',role='Requirements Designer',engine='codex',log=log,seconds=1,ok=True)
        self.assertEqual((row['models'],row['cost_usd'],row['level']),(['gpt-6.2-sol'],3.0,'hard'))


class FallbackTests(unittest.TestCase):
    def attempts(self,first_output):
        started=[]
        class FakeProcess:
            def __init__(self,command,**kwargs):
                started.append(command[command.index('--model')+1]);self.output=kwargs['stdout']
                self.returncode=1 if len(started)==1 else 0
            def communicate(self,data):
                if len(started)==1:self.output.write(first_output.encode());self.output.flush()
            def poll(self):return self.returncode
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);choice=m.choose(root,'codex','design')
            with patch.object(d,'start_process',FakeProcess),patch.object(d.engines,'codex_access',lambda *_:[]), \
                 patch.object(d.usage,'report'),patch('sys.stderr'):
                try:d.run_worker(root/'journal.sqlite3','r','Requirements Designer','codex',root,'x',root/'r.jsonl',
                                 lambda:None,measure=u.Run(root,'design',(1,),choice))
                except ValueError:pass
        return started

    def test_codex_tries_the_fallback_once_if_nothing_happened(self):
        self.assertEqual(self.attempts('{"type":"turn.failed","error":{"message":"model not found"}}\n'),
                         ['gpt-6.2-sol','gpt-6.1-sol'])

    def test_no_second_attempt_after_the_worker_did_something(self):
        self.assertEqual(self.attempts('{"type":"item.completed","item":{"type":"command_execution"}}\n'),['gpt-6.2-sol'])


if __name__=='__main__':unittest.main()

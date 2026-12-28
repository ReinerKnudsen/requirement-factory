"""Usage per run: read from the engine output, kept on a branch of its own."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import factory_usage as u


def jsonl(*events):
    return 'Warnung als Klartext\n'+'\n'.join(json.dumps(e) for e in events)


CLAUDE=jsonl({'type':'system','subtype':'init','model':'claude-sonnet-x'},
             {'type':'result','total_cost_usd':1.23456,'modelUsage':{
                 'claude-sonnet-x':{'inputTokens':10,'cacheReadInputTokens':1000,'cacheCreationInputTokens':90,'outputTokens':50},
                 'claude-haiku-x':{'inputTokens':5,'outputTokens':5}}})
CODEX=jsonl({'type':'thread.started'},
            {'type':'turn.completed','usage':{'input_tokens':100,'cached_input_tokens':40,'output_tokens':7}},
            {'type':'turn.completed','usage':{'input_tokens':200,'cached_input_tokens':0,'output_tokens':3}})


class ReadTests(unittest.TestCase):
    def test_claude_counts_all_models_and_cached_tokens(self):
        self.assertEqual(u.read(CLAUDE),u.Usage(['claude-haiku-x','claude-sonnet-x'],1105,1000,55,1.2346))

    def test_codex_adds_its_turns_and_reports_no_cost(self):
        self.assertEqual(u.read(CODEX),u.Usage([],300,40,10,None))

    def test_a_run_without_a_result_has_no_numbers(self):
        self.assertEqual(u.read('claude: command failed\n'),u.Usage())

    def test_a_run_that_never_reached_the_model_has_no_cost(self):
        log=jsonl({'type':'result','is_error':True,'total_cost_usd':0,'modelUsage':{}})
        self.assertIsNone(u.read(log).cost_usd)


class BranchTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.temp=Path(temp.name)
        self.git(self.temp,'init','--bare','-q','-b','main','server.git')
        self.first=self.clone('first');self.second=self.clone('second')

    def git(self,folder,*args):
        return subprocess.run(['git','-C',str(folder),*args],check=True,capture_output=True,text=True).stdout

    def clone(self,name):
        self.git(self.temp,'clone','-q','server.git',name)
        return self.temp/name

    def report(self,root,run_id,task='design',features=(13,),log=CLAUDE):
        with patch('builtins.print'),patch.dict('os.environ',{'GITHUB_STEP_SUMMARY':str(self.temp/'summary.md')}):
            u.report(u.Run(root,task,features),run_id=run_id,role='Requirements Designer',engine='claude',
                     log=log,seconds=12.4,ok=True)

    def test_runs_of_two_computers_end_up_on_one_branch(self):
        self.report(self.first,'a')
        self.report(self.second,'b',task='integrate',features=(13,20))
        u.fetch(self.first)
        rows=u.entries(self.first)
        self.assertEqual(sorted((r['run'],r['task'],r['seconds']) for r in rows),[('a','design',12),('b','integrate',12)])
        self.assertEqual([r['run'] for r in u.of_feature(rows,13)],['a'])
        self.assertEqual(u.overview(rows).splitlines(),
                         ['Feature #13: 1 Lauf · 1.160 Tokens · etwa 1,23 $',
                          'Über mehrere Features: 1 Lauf · 1.160 Tokens · etwa 1,23 $',
                          'Gesamt: 2 Läufe · 2.320 Tokens · etwa 2,47 $'])
        self.assertIn('Requirements Designer · #13 · design',(self.temp/'summary.md').read_text(encoding='utf-8'))
        self.assertEqual(self.git(self.first,'status','--porcelain'),'')

    def test_sums_say_how_many_runs_have_a_cost(self):
        self.report(self.first,'a');self.report(self.first,'b',log=CODEX)
        self.assertEqual(u.total(u.entries(self.first)),'2 Läufe · 1.470 Tokens · etwa 1,23 $ (Kosten von 1 Lauf)')

    def test_no_branch_yet(self):
        self.assertEqual(u.entries(self.first),[])
        self.assertEqual(u.overview([]),'Noch keine Läufe festgehalten.')

    def test_a_failure_to_keep_the_usage_never_fails_the_run(self):
        with patch('sys.stderr'):
            self.report(self.temp/'no-repository','a')


class DispatcherTests(unittest.TestCase):
    def test_a_worker_run_is_measured_also_when_it_fails(self):
        import factory_dispatch as d
        class FakeProcess:
            returncode=1
            def __init__(self,command,**kwargs):self.output=kwargs['stdout']
            def communicate(self,data):self.output.write(CLAUDE.encode())
            def poll(self):return self.returncode
        seen=[]
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'journal.sqlite3';about=u.Run(Path(temp),'design',(13,))
            with patch.object(d,'start_process',FakeProcess),patch.object(d.usage,'report',lambda run,**facts:seen.append((run,facts))), \
                 patch('sys.stderr'),self.assertRaises(ValueError):
                d.run_worker(path,'r1','Requirements Designer','claude',Path(temp),'x',Path(temp)/'r1.jsonl',lambda:None,measure=about)
        (run,facts),=seen
        self.assertEqual((run,facts['ok'],u.read(facts['log']).output_tokens),(about,False,55))


if __name__=='__main__':unittest.main()

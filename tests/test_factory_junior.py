"""No inference: when the Junior Engineer reads a feature, what it gets, and how the models reach the default branch."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0,str(SCRIPTS))
import factory_dispatch as d
import factory_engine as engines
import factory_junior as j
d.source_package()
from factory_source.model import Actor,Contribution

BINDING='| Verwendeter Factory-Commit | {} |\n| Domänenmodell | [Modell](modelle/begriffe.md) |\n'


def answer(text):
    return json.dumps({'type':'result','subtype':'success','is_error':False,'result':text})


class Bot:
    project={'id':7,'web_url':'https://git.example.test/g/p','default_branch':'main'}
    user={'id':10}
    def __init__(self):
        self.issue={'iid':2,'state':'opened','labels':['RE-Ausarbeitung-bestaetigt'],'updated_at':'v1','description':'Eine Retoure annehmen.'}
        self.comments=[];self.requests=[];self.merged=[]
    def show(self,iid):return self.issue
    def contributions(self,iid):
        me=Actor(id='10',name='bot',kind='bot',is_self=True)
        return [Contribution(id=str(i),author=me,created_at=f'2026-12-26T20:0{i}:00Z',body=b,question_ids=[]) for i,b in enumerate(self.comments)]
    def write(self,iid,kind,body,expected=None):
        self.comments.append(body);return {'id':900+len(self.comments)}
    def change_request(self,branch,base,title,body):self.requests.append((branch,base));return 'url'
    def merge_change_request(self,branch,base):self.merged.append(branch);return 'url'


class Project(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.temp=Path(temp.name);self.bot=Bot();self.path=self.temp/'journal.sqlite3'
        self.origin=self.temp/'origin';self.origin.mkdir()
        self.git(self.origin,'init','-q','-b','main')
        self.save({'factory.md':BINDING.format('a'*40),'pbis/feature-2/PBI-2-01-annehmen.md':'PBI eins','pbis/feature-2/README.md':'Übersicht',
                   'pbis/feature-22/PBI-22-01-fremd.md':'Fremd','freigaben/feature-2-1.md':'Freigabe'})
        self.root=self.temp/'project'
        subprocess.check_call(['git','clone','-q',str(self.origin),str(self.root)])
        for key,value in (('user.name','Bot'),('user.email','bot@example.test')):self.git(self.root,'config',key,value)

    def git(self,root,*args):return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.PIPE,text=True).strip()

    def save(self,files,root=None):
        root=root or self.origin
        for name,text in files.items():
            (root/name).parent.mkdir(parents=True,exist_ok=True);(root/name).write_text(text,encoding='utf-8')
        self.git(root,'add','-A')
        self.git(root,'-c','user.name=Test','-c','user.email=test@example.test','commit','-q','-m','Stand')
        return self.git(root,'rev-parse','HEAD')


class JuniorTests(Project):
    def run_junior(self,output,code=0):
        """Runs launch_junior with a fake engine; returns (result, started follow-up, what the engine got)."""
        started,seen=[],{}
        def process(command,**kwargs):
            seen.update(command=command,files=list(Path(kwargs['cwd']).iterdir()))
            def communicate(text):
                seen['prompt']=text.decode();kwargs['stdout'].write(output.encode())
            return SimpleNamespace(returncode=code,communicate=communicate,poll=lambda:code)
        d.setup(self.path,self.bot.project['web_url'])
        with patch.object(d,'start_process',side_effect=process):
            ok=d.launch_junior(self.path,self.bot,2,self.root,self.temp/'trees','claude',lambda *a:started.append(a) or True)
        return ok,started,seen

    def test_findings_are_posted_unchanged_and_go_to_the_analyst(self):
        ok,started,seen=self.run_junior(answer('1. AK-2-01-01: Was gilt ohne Beleg?'))
        self.assertEqual((ok,started),(True,[(2,901,'junior-findings')]))
        self.assertTrue(self.bot.comments[0].endswith('1. AK-2-01-01: Was gilt ohne Beleg?'))
        self.assertEqual(j.last_checked(self.bot.contributions(2)),self.git(self.origin,'rev-parse','main'))
        # an empty folder, no tools, and only this feature with its PBIs
        self.assertEqual((seen['files'],seen['command']),([],engines.text_command('claude',d.models.choose(self.root,'claude','junior'))))
        self.assertIn('Eine Retoure annehmen.',seen['prompt']);self.assertIn('PBI eins',seen['prompt'])
        for foreign in ('Fremd','Übersicht','Freigabe\n'):self.assertNotIn(foreign,seen['prompt'])

    def test_no_findings_need_no_analyst(self):
        ok,started,_=self.run_junior(answer('Keine Befunde.'))
        self.assertEqual((ok,started,len(self.bot.comments)),(True,[],1))

    def test_a_failed_run_or_empty_answer_is_no_report(self):
        for output,code in (('',0),(answer('1. Etwas'),1)):
            ok,started,_=self.run_junior(output,code)
            self.assertEqual((ok,started,self.bot.comments),(False,[],[]))

    def test_not_while_a_question_reopened_the_feature(self):
        self.bot.issue['labels']=['RE-Analyse']
        self.assertEqual(self.run_junior('')[:2],(True,[]))
        self.assertEqual(self.bot.comments,[])

    def test_again_only_after_a_new_approval_or_other_pbis(self):
        self.bot.comments=[j.comment(self.git(self.origin,'rev-parse','main'),'1. Etwas')]
        def due(files):
            commit=self.save(files);self.git(self.root,'fetch','-q','origin')
            return j.due(self.root,commit,2,self.bot.contributions(2))
        self.assertFalse(due({'pbis/feature-2/PBI-2-01-annehmen.md':'angepasst','pbis/feature-22/PBI-22-02-neu.md':'x'}))
        self.assertTrue(due({'freigaben/feature-2-9.md':'neu'}))
        self.bot.comments.append(j.comment(self.git(self.origin,'rev-parse','main'),'Keine Befunde.'))
        self.assertTrue(due({'pbis/feature-2/PBI-2-02-ablehnen.md':'neu'}))
        self.bot.comments.append(j.comment('0'*40,'Keine Befunde.'))
        self.assertTrue(due({'README.md':'x'}))

    def test_a_report_nobody_sorted_goes_to_the_analyst_without_a_second_reading(self):
        self.bot.comments=[j.comment(self.git(self.origin,'rev-parse','main'),'1. Etwas'),'Prüfvermerk']
        ok,started,seen=self.run_junior('')
        self.assertEqual((ok,started,seen),(True,[(2,'0','junior-findings')],{}))
        self.bot.comments.append(d.JUNIOR_REVIEWED+'\n\nErledigt.')
        self.assertEqual(self.run_junior('')[:2],(True,[]))
        self.bot.comments=[j.comment(self.git(self.origin,'rev-parse','main'),'Keine Befunde.')]
        self.assertIsNone(j.unreviewed(self.bot.contributions(2)))

    def test_a_comment_on_an_accepted_feature_catches_up_on_the_report(self):
        started=[]
        self.git(self.origin,'branch','claude/re-design-2-1')
        self.bot.comments=[j.comment(self.git(self.origin,'rev-parse','main'),'1. Etwas')]
        def missed(check=False):
            with patch.object(d,'candidates',return_value=[(2,5)]):
                return d.accept_missed(self.bot,2,self.root,'claude',lambda *a:started.append(a) or True,check)
        self.assertTrue(missed(check=True)['would_start']);self.assertEqual(started,[])
        self.assertTrue(missed()['ok']);self.assertEqual(started,[(2,'0','junior-findings'),(2,'0','ui')])
        self.bot.comments.append(d.JUNIOR_REVIEWED+'\n\nErledigt.')
        self.assertFalse(missed()['started'])

    def test_reads_the_answer_of_both_engines(self):
        codex=json.dumps({'type':'item.completed','item':{'type':'agent_message','text':'1. Etwas'}})
        self.assertEqual(j.report_text('Hinweis\n'+codex+'\n{"type":"turn.completed"}'),'1. Etwas')
        self.assertEqual(j.report_text(json.dumps({'type':'result','is_error':True,'result':'Limit'})),'')
        self.assertEqual(engines.text_command('codex')[-1],'-')


class ModelTests(Project):
    def branch(self,files):
        self.git(self.root,'checkout','-q','-B','claude/re-feature-2-1','origin/main')
        self.save(files,self.root)

    def test_models_of_an_accepted_feature_are_merged(self):
        self.branch({'domain-model.md':'Begriffe','modelle/begriffe.md':'B-01','factory.md':BINDING.format('a'*40)+'| Weiteres | x |\n'})
        self.assertEqual(d.publish_models(self.bot,2,self.root,'main'),'url')
        self.assertEqual((self.bot.merged,self.bot.comments),(['claude/re-feature-2-1'],[]))
        self.assertEqual(self.git(self.origin,'rev-parse','claude/re-feature-2-1'),self.git(self.root,'rev-parse','HEAD'))

    def test_alignment_merges_the_models_and_leaves_the_branch_for_the_findings(self):
        self.git(self.origin,'branch','claude/re-feature-2-1')
        prompts=[]
        def process(command,**kwargs):
            def communicate(text):
                prompts.append(text.decode())
                if len(prompts)==1:self.save({'domain-model.md':'Begriffe'},Path(kwargs['cwd']))
            return SimpleNamespace(returncode=0,communicate=communicate,poll=lambda:0)
        d.setup(self.path,self.bot.project['web_url'])
        with patch.object(d,'start_process',side_effect=process):
            for event,mode in ((8,'concept-sync'),(901,'junior-findings')):
                self.assertTrue(d.launch(self.path,self.bot,2,event,self.root,Path('/analyst_source.py'),self.temp/'trees',
                                         from_config=True,engine='claude',mode=mode))
        self.assertEqual(self.bot.merged,['claude/re-feature-2-1'])
        self.assertIn('git merge origin/main',prompts[0]);self.assertIn('Beitrag 901',prompts[1])

    def test_anything_else_on_the_branch_stays_there_and_is_reported(self):
        for files,reason in (({'domain-model.md':'x','pbis/feature-2/PBI-2-01-annehmen.md':'heimlich'},'PBI-2-01-annehmen.md'),
                             ({'factory.md':BINDING.format('b'*40)},'Factory-Bindung'),
                             ({'factory.md':BINDING.format('a'*40).replace('modelle/begriffe.md','CLAUDE.md'),'CLAUDE.md':'x'},'CLAUDE.md')):
            self.bot.comments=[]
            self.branch(files)
            self.assertIsNone(d.publish_models(self.bot,2,self.root,'main'))
            self.assertEqual((self.bot.requests,self.bot.merged),([],[]))
            self.assertIn(reason,self.bot.comments[0])

    def test_nothing_to_merge_or_an_open_question(self):
        self.git(self.root,'checkout','-q','-B','claude/re-feature-2-1','origin/main')
        self.assertIsNone(d.publish_models(self.bot,2,self.root,'main'))
        self.branch({'domain-model.md':'Begriffe'});self.bot.issue['labels']=['RE-Analyse']
        self.assertIsNone(d.publish_models(self.bot,2,self.root,'main'))
        self.assertEqual((self.bot.requests,self.bot.comments),([],[]))


if __name__=='__main__':unittest.main()

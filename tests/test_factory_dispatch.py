"""No inference or real GitLab: trigger boundaries and persistent start protection."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import subprocess
import unittest
from unittest.mock import patch
from types import SimpleNamespace

SCRIPTS=Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0,str(SCRIPTS))
import factory_dispatch as d
d.source_package()  # makes factory_source importable, also when this file runs alone


class Bot:
    prefix='projects/7/'
    project={'id':7,'web_url':'https://gitlab.example.test/g/p','default_branch':'main'}
    user={'id':10}
    def __init__(self):
        self.issue={'iid':1,'project_id':7,'state':'opened','labels':['RE-Eingang'],'updated_at':'version-1'}
        self.events=[{'id':2,'label':{'name':'RE-Eingang'},'action':'add','user':{'id':20},'created_at':'2026-12-15T12:00:00Z'}]
    def call(self,method,endpoint):
        assert method=='GET'
        return self.events if 'resource_label_events' in endpoint else [self.issue]
    def show(self,iid):return self.issue
    def contributions(self,iid):return []
    def issue_path(self,iid):return self.prefix+f'issues/{iid}'
    def phase(self,iid,name,expected):
        assert expected==self.issue['updated_at']
        self.issue['labels']=[name]


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'journal.sqlite3';self.bot=Bot()
        self.start='2026-12-15T11:00:00+00:00'

    def test_human_label_add_after_enabling_is_candidate(self):
        self.assertEqual(list(d.candidates(self.bot,self.start)),[(1,2)])

    def test_existing_labels_not_replayed(self):
        self.assertEqual(list(d.candidates(self.bot,'2026-12-15T13:00:00+00:00')),[])

    def test_bot_add_and_removed_label_do_not_start(self):
        self.bot.events[0]['user']['id']=10
        self.assertEqual(list(d.candidates(self.bot,self.start)),[])
        self.bot.events[0]['user']['id']=20;self.bot.events[0]['action']='remove'
        self.assertEqual(list(d.candidates(self.bot,self.start)),[])

    def test_latest_remove_wins_even_with_stale_issue_list(self):
        self.bot.events.append(dict(self.bot.events[0],id=3,action='remove'))
        self.assertEqual(list(d.candidates(self.bot,self.start)),[])

    def test_conflicting_phases_are_not_guessed(self):
        self.bot.issue['labels'].append('RE-Analyse')
        self.assertEqual(list(d.candidates(self.bot,self.start)),[])

    def test_design_and_qs_block_accidental_analysis_start(self):
        for phase in ('RE-Design','RE-QS'):
            self.bot.issue['labels']=['RE-Eingang',phase]
            self.assertEqual(list(d.candidates(self.bot,self.start)),[])

    def test_issue_and_work_item_routes_have_same_identity(self):
        base=self.bot.project['web_url']
        for route in ('issues','work_items'):
            self.assertTrue(d.same_issue(base+f'/-/{route}/1',base,1))
            self.assertTrue(d.same_issue(base+f'/-/{route}/1/?view=details#note_3',base,1))

    def test_other_project_host_or_iid_not_the_same_issue(self):
        base=self.bot.project['web_url']
        for url in (base+'/-/issues/2',base+'other/-/issues/1','https://other.invalid/g/p/-/issues/1','http://[invalid'):
            self.assertFalse(d.same_issue(url,base,1))

    def test_foreign_project_rejected(self):
        self.bot.issue['project_id']=8
        with self.assertRaises(ValueError):list(d.candidates(self.bot,self.start))

    def test_no_second_automatic_round_even_for_new_event(self):
        d.setup(self.path,'https://gitlab.example.test/g/p')
        self.assertTrue(d.reserve(self.path,1,2))
        d.job_state(self.path,1,'waiting','run-id')
        self.assertFalse(d.reserve(self.path,1,3))

    def test_restart_preserves_enable_time_and_reservation(self):
        old=d.setup(self.path,'https://gitlab.example.test/g/p')
        d.reserve(self.path,1,2)
        self.assertEqual(d.setup(self.path,old['url'])['enabled_at'],old['enabled_at'])
        self.assertFalse(d.reserve(self.path,1,2))
        with self.assertRaises(ValueError):d.setup(self.path,'https://gitlab.example.test/g/other')

    def test_one_local_watcher_at_a_time(self):
        d.setup(self.path,'https://gitlab.example.test/g/p')
        with d.single_dispatcher(self.path):
            with self.assertRaises(OSError):
                with d.single_dispatcher(self.path):pass

    def test_failed_preparation_visible_and_no_automatic_retry(self):
        d.setup(self.path,self.bot.project['web_url']);d.reserve(self.path,1,2)
        with patch.object(d.subprocess,'run',side_effect=OSError('synthetic')):
            d.launch(self.path,self.bot,1,2,Path(self.temp.name),Path('/helper.py'),Path(self.temp.name)/'trees')
        data=d.activity.snapshot(self.path)
        self.assertEqual(data['runs'][0]['status'],'cancelled')
        self.assertFalse(d.reserve(self.path,1,2))

    def test_isolated_branch_and_explicit_wait_survive_process_exit(self):
        origin=Path(self.temp.name)/'origin';origin.mkdir()
        def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.PIPE)
        git(origin,'init','-b','main')
        git(origin,'-c','user.name=Test','-c','user.email=test@example.test','commit','--allow-empty','-m','Initial')
        root=Path(self.temp.name)/'project'
        subprocess.check_call(['git','clone','-q',str(origin),str(root)])
        d.setup(self.path,self.bot.project['web_url']);d.reserve(self.path,1,2)
        seen={}
        test=self
        class FakeProcess:
            returncode=0
            def communicate(self,prompt):
                seen['prompt']=prompt.decode()
                row=d.activity.snapshot(test.path)['runs'][0]
                d.activity.change(test.path,row['id'],'waiting','Antwort im Issue benötigt')
            def poll(self):return 0
        def start(command,**kwargs):seen['command']=command;return FakeProcess()
        with patch.object(d,'start_process',side_effect=start):
            d.launch(self.path,self.bot,1,2,root,Path('/helper.py'),Path(self.temp.name)/'trees')
        row=d.activity.snapshot(self.path)['runs'][0]
        self.assertEqual(row['status'],'waiting')
        self.assertEqual(self.bot.issue['labels'],['RE-Analyse'])
        self.assertNotEqual(row['workspace'],str(root))
        self.assertIn('codex/re-feature-1-2',git(Path(row['workspace']),'branch','--show-current').decode())
        self.assertIn('approval_policy="never"',seen['command'])
        self.assertIn('permissions.factory.network.domains={"gitlab.example.test"="allow"}',seen['command'])
        self.assertNotIn('--dangerously-bypass-approvals-and-sandbox',seen['command'])
        self.assertIn('starte selbst keine',seen['prompt'])
        self.assertEqual(git(root,'status','--porcelain'),b'')

    def test_separate_credential_checkout_is_explicit_and_both_remotes_checked(self):
        root=Path(self.temp.name)/'project';creds=Path(self.temp.name)/'bot'
        seen=[]
        helper=SimpleNamespace(project_location=lambda url:None,local_token=lambda p:seen.append(p) or 'synthetic',
                               Analyst=lambda url,token:self.bot,AccessError=ValueError)
        with patch.object(d,'load_helper',return_value=helper),patch.object(d.activity,'location',return_value=self.path),patch.object(d.subprocess,'check_output',return_value=self.bot.project['web_url']) as remote:
            code=d.main(['--project-root',str(root),'--credential-root',str(creds),'--project-url',self.bot.project['web_url'],'--analyst-helper','/helper.py','init'])
        self.assertEqual(code,0)
        self.assertEqual(seen,[creds.resolve()])
        self.assertEqual({call.args[0][2] for call in remote.call_args_list},{str(root.resolve()),str(creds.resolve())})


    def test_factory_source_json_replaces_url_and_helper_arguments(self):
        root=Path(self.temp.name)/'project'
        common,config,_=d.source_package()
        cfg=config.build('https://linear.app/acme/team/MAT',repository='https://github.com/acme/webshop')
        opened=[]
        registry=SimpleNamespace(open_source=lambda checkout,given:opened.append((checkout,given)) or (given,self.bot))
        with patch.object(d,'source_package',return_value=(common,SimpleNamespace(load=lambda r:cfg),registry)),\
             patch.object(d.activity,'location',return_value=self.path),\
             patch.object(d.subprocess,'check_output',return_value='https://github.com/acme/webshop.git'):
            code=d.main(['--project-root',str(root),'init'])
        self.assertEqual(code,0)
        self.assertEqual(opened,[(root.resolve(),cfg)])
        with patch.object(d.activity,'location',return_value=self.path):
            self.assertEqual(d.main(['--project-root',str(root),'--project-url','https://x.test/a/b','init']),2)

    def test_prompt_names_only_the_checkout_when_the_source_comes_from_config(self):
        origin=Path(self.temp.name)/'origin';origin.mkdir()
        def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.PIPE)
        git(origin,'init','-b','main')
        git(origin,'-c','user.name=Test','-c','user.email=test@example.test','commit','--allow-empty','-m','Initial')
        root=Path(self.temp.name)/'project'
        subprocess.check_call(['git','clone','-q',str(origin),str(root)])
        d.setup(self.path,self.bot.project['web_url']);d.reserve(self.path,1,2)
        seen={}
        class FakeProcess:
            returncode=0
            def communicate(self,prompt):seen['prompt']=prompt.decode()
            def poll(self):return 0
        with patch.object(d,'start_process',return_value=FakeProcess()):
            d.launch(self.path,self.bot,1,2,root,Path('/analyst_source.py'),Path(self.temp.name)/'trees',from_config=True)
        self.assertIn('/analyst_source.py mit --project-root',seen['prompt'])
        self.assertNotIn('--project-url',seen['prompt'])

    def test_run_starts_exactly_the_named_issue_once(self):
        started=[];d.setup(self.path,self.bot.project['web_url'])
        answer=d.run_once(self.path,self.bot,1,lambda iid,event:started.append((iid,event)) or True)
        self.assertEqual(answer,{'issue':1,'started':True,'event':2,'ok':True})
        self.assertEqual(started,[(1,2)])
        again=d.run_once(self.path,self.bot,1,lambda iid,event:started.append((iid,event)))
        self.assertFalse(again['started']);self.assertEqual(len(started),1)

    def test_run_ignores_enable_time_but_not_who_set_the_label(self):
        # Old event: the label event is the trigger, so it still counts ...
        self.bot.events[0]['created_at']='2020-01-01T00:00:00Z'
        d.setup(self.path,self.bot.project['web_url'])
        self.assertTrue(d.run_once(self.path,self.bot,1,lambda i,e:True)['started'])
        # ... but a label set by the bot itself never starts a run.
        other=Bot();other.events[0]['user']={'id':10}
        path=Path(self.temp.name)/'other.sqlite3';d.setup(path,other.project['web_url'])
        self.assertFalse(d.run_once(path,other,1,lambda i,e:self.fail('started'))['started'])

    def test_check_decides_without_starting_or_reserving(self):
        d.setup(self.path,self.bot.project['web_url'])
        self.assertTrue(d.run_once(self.path,self.bot,1,lambda i,e:self.fail('started'),check=True)['would_start'])
        self.assertTrue(d.reserve(self.path,1,2))

    def test_run_needs_issue_and_issue_needs_run(self):
        with patch.object(d.activity,'location',return_value=self.path):
            self.assertEqual(d.main(['--project-root',self.temp.name,'run']),2)
            self.assertEqual(d.main(['--project-root',self.temp.name,'--issue','1','scan']),2)

    def test_claude_engine_gets_its_own_branch_and_command(self):
        origin=Path(self.temp.name)/'origin';origin.mkdir()
        def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.PIPE)
        git(origin,'init','-b','main')
        git(origin,'-c','user.name=Test','-c','user.email=test@example.test','commit','--allow-empty','-m','Initial')
        root=Path(self.temp.name)/'project'
        subprocess.check_call(['git','clone','-q',str(origin),str(root)])
        d.setup(self.path,self.bot.project['web_url']);d.reserve(self.path,1,2)
        seen={}
        class FakeProcess:
            returncode=0
            def communicate(self,prompt):seen['prompt']=prompt.decode()
            def poll(self):return 0
        def start(command,**kwargs):seen.update(command=command,cwd=kwargs['cwd']);return FakeProcess()
        with patch.object(d,'start_process',side_effect=start):
            ok=d.launch(self.path,self.bot,1,2,root,Path('/analyst_source.py'),Path(self.temp.name)/'trees',
                        from_config=True,engine='claude')
        self.assertTrue(ok)
        row=d.activity.snapshot(self.path)['runs'][0]
        self.assertIn('claude/re-feature-1-2',git(Path(row['workspace']),'branch','--show-current').decode())
        self.assertEqual(seen['command'][:2],['claude','-p'])
        self.assertEqual(seen['cwd'],row['workspace'])
        self.assertIn('use-analyst/SKILL.md',seen['prompt'])

    def answering(self,comments,labels=('RE-Analyse',)):
        from factory_source.model import Actor,Contribution
        me=Actor(id='10',name='bot',kind='bot',is_self=True);re_=Actor(id='20',name='re',kind='human',is_self=False)
        self.bot.issue['labels']=list(labels)
        self.bot.contributions=lambda iid:[Contribution(id=str(i),author=me if who=='bot' else re_,created_at=f'2026-12-18T20:0{i}:00Z',
                                                        body=body,question_ids=[q for q in ['F1.1','F1.2'] if body.startswith(q)])
                                           for i,(who,body) in enumerate(comments)]

    def test_answer_with_question_id_starts_follow_up(self):
        self.answering([('bot','F1.1: Wer?'),('re','F1.1: Die Disposition.')])
        started=[]
        answer=d.answer_once(self.bot,1,lambda iid,event:started.append((iid,event)) or True)
        self.assertEqual((answer['started'],started),(True,[(1,'1')]))

    def test_no_follow_up_without_new_answer_or_outside_analysis(self):
        self.answering([('re','F1.1: Die Disposition.'),('bot','Danke, eingearbeitet.')])
        self.assertFalse(d.answer_once(self.bot,1,lambda i,e:self.fail('started'))['started'])
        self.answering([('bot','F1.1: Wer?'),('re','Nur ein Kommentar ohne ID')])
        self.assertFalse(d.answer_once(self.bot,1,lambda i,e:self.fail('started'))['started'])
        self.answering([('bot','F1.1: Wer?'),('re','F1.1: Die Disposition.')],labels=('RE-Design',))
        self.assertFalse(d.answer_once(self.bot,1,lambda i,e:self.fail('started'))['started'])

    def test_a_note_on_a_passage_counts_like_an_answer(self):
        self.answering([('bot','F1.1: Welche Frist?'),('re','Anmerkung zu Konzept, ABLAUF:\n> „Die Rückgabe“\n\nBitte genauer.')])
        self.assertTrue(d.answer_once(self.bot,1,lambda i,e:self.fail('started'),check=True)['would_start'])
        self.answering([('bot','F1.1: Welche Frist?'),('re','Eine Anmerkung zu später.')])
        self.assertFalse(d.answer_once(self.bot,1,lambda i,e:self.fail('started'))['started'])

    def test_any_comment_of_a_person_in_review_returns_to_analysis(self):
        phases=[];self.bot.phase=lambda iid,name,expected:phases.append(name)
        self.answering([('bot','Bitte sichten.'),('re','Bitte noch die Rückgabe ergänzen.')],labels=('RE-Umfang-zur-Sichtung','Kunde'))
        self.assertTrue(d.answer_once(self.bot,1,lambda i,e:self.fail('started'),check=True)['would_start'])
        self.assertEqual(phases,[])
        self.assertTrue(d.answer_once(self.bot,1,lambda i,e:phases==['RE-Analyse'])['ok'])
        self.answering([('re','Bitte ergänzen.'),('bot','Bitte sichten.')],labels=('RE-Umfang-zur-Sichtung',))
        self.assertFalse(d.answer_once(self.bot,1,lambda i,e:self.fail('started'))['started'])

    def test_follow_up_continues_on_the_branch_of_the_earlier_round(self):
        origin=Path(self.temp.name)/'origin';origin.mkdir()
        def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.PIPE)
        git(origin,'init','-b','main')
        git(origin,'-c','user.name=Test','-c','user.email=test@example.test','commit','--allow-empty','-m','Initial')
        git(origin,'branch','claude/re-feature-1-2')
        root=Path(self.temp.name)/'project'
        subprocess.check_call(['git','clone','-q',str(origin),str(root)])
        d.setup(self.path,self.bot.project['web_url'])
        self.bot.issue['labels']=['RE-Analyse']
        seen={}
        class FakeProcess:
            returncode=0
            def communicate(self,prompt):seen['prompt']=prompt.decode()
            def poll(self):return 0
        self.bot.phase=lambda *a:self.fail('phase must not change')
        with patch.object(d,'start_process',return_value=FakeProcess()):
            ok=d.launch(self.path,self.bot,1,'77',root,Path('/analyst_source.py'),Path(self.temp.name)/'trees',
                        from_config=True,engine='claude',mode='answer')
        self.assertTrue(ok)
        row=d.activity.snapshot(self.path)['runs'][0]
        self.assertEqual(git(Path(row['workspace']),'branch','--show-current').decode().strip(),'claude/re-feature-1-2')
        self.assertIn('Fortsetzung der Analyse',seen['prompt'])

    # --- Requirements Designer (DEC-018) -------------------------------------------------

    def approved(self):
        self.bot.issue['labels']=['RE-Umfang-bestaetigt']
        self.bot.issue.update(title='Retouren',description='Ziel: Retouren online in 14 Tagen.')
        self.bot.events=[{'id':5,'label':{'name':'RE-Umfang-bestaetigt'},'action':'add','user':{'id':20},'created_at':'2026-12-19T12:00:00Z'}]

    def test_approval_by_a_person_starts_the_designer_once_per_approval(self):
        self.approved()
        self.assertEqual(list(d.candidates(self.bot,self.start,d.APPROVAL)),[(1,5)])
        self.assertEqual(list(d.candidates(self.bot,self.start)),[])  # no analyst start
        d.setup(self.path,self.bot.project['web_url'])
        started=[]
        answer=d.design_once(self.path,self.bot,1,lambda i,e:started.append((i,e)) or True)
        self.assertEqual((answer['started'],started),(True,[(1,5)]))
        self.assertFalse(d.design_once(self.path,self.bot,1,lambda i,e:self.fail('twice'))['started'])
        # A renewed approval later (new label event) is a new assignment.
        self.assertTrue(d.reserve(self.path,1,9,design=True))

    def test_approval_may_sit_next_to_the_phase_it_replaces(self):
        # On GitHub and GitLab the RE adds the approval without removing RE-Umfang-zur-Sichtung by hand.
        self.approved();self.bot.issue['labels']=['RE-Umfang-zur-Sichtung','RE-Umfang-bestaetigt']
        self.assertEqual(list(d.candidates(self.bot,self.start,d.APPROVAL)),[(1,5)])
        self.bot.issue['labels']=['RE-Design','RE-Umfang-bestaetigt']  # a later phase is not guessed away
        self.assertEqual(list(d.candidates(self.bot,self.start,d.APPROVAL)),[])

    def test_bot_set_approval_does_not_start_the_designer(self):
        self.approved();self.bot.events[0]['user']['id']=10
        d.setup(self.path,self.bot.project['web_url'])
        self.assertFalse(d.design_once(self.path,self.bot,1,lambda i,e:self.fail('started'))['started'])

    def git_project(self,*branches):
        origin=Path(self.temp.name)/'origin';origin.mkdir()
        def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.PIPE)
        git(origin,'init','-b','main')
        git(origin,'-c','user.name=Test','-c','user.email=test@example.test','commit','--allow-empty','-m','Initial')
        for branch in branches:git(origin,'branch',branch)
        root=Path(self.temp.name)/'project'
        subprocess.check_call(['git','clone','-q',str(origin),str(root)])
        for key,value in (('user.name','Bot'),('user.email','bot@example.test')):git(root,'config',key,value)
        return root,git

    def test_accepting_the_elaboration_merges_it_and_starts_the_alignment(self):
        root,git=self.git_project('claude/re-design-1-5')
        self.bot.issue['labels']=['RE-Design','RE-Ausarbeitung-bestaetigt']
        self.bot.events=[{'id':8,'label':{'name':'RE-Ausarbeitung-bestaetigt'},'action':'add','user':{'id':20},'created_at':'2026-12-22T21:00:00Z'}]
        calls=[];started=[]
        self.bot.change_request=lambda branch,base,title,body:calls.append(('open',branch,base,body)) or 'url'
        def merge(branch,base):
            calls.append(('merge',branch,base,self.bot.issue['labels'][:]));return 'url'
        self.bot.merge_change_request=merge
        start=lambda iid,event,mode:started.append((iid,event,mode)) or True
        self.assertTrue(d.accept_once(self.bot,1,root,'claude',start,check=True)['would_start'])
        self.assertEqual(calls,[])
        self.assertTrue(d.accept_once(self.bot,1,root,'claude',start)['ok'])
        self.assertEqual([c[:3] for c in calls],[('open','claude/re-design-1-5','main'),('merge','claude/re-design-1-5','main')])
        self.assertIn('RE-Ausarbeitung-bestaetigt',calls[0][3])
        self.assertEqual(calls[1][3],['RE-Ausarbeitung-bestaetigt'])  # phase set before the merge
        self.assertEqual(started,[(1,8,'concept-sync'),(1,8,'junior'),(1,8,'ui')])
        # the merge event that follows finds the issue accepted and starts nothing more
        self.assertFalse(d.merged_once(self.bot,'claude/re-design-1-5','sha',start)['started'])
        self.assertEqual(len(started),3)

    def test_a_failed_merge_leaves_the_elaboration_in_review(self):
        root,git=self.git_project('claude/re-design-1-5')
        self.bot.issue['labels']=['RE-Ausarbeitung-bestaetigt']
        self.bot.events=[{'id':8,'label':{'name':'RE-Ausarbeitung-bestaetigt'},'action':'add','user':{'id':20},'created_at':'2026-12-22T21:00:00Z'}]
        self.bot.change_request=lambda *a:'url'
        def merge(branch,base):raise RuntimeError('Konflikt')
        self.bot.merge_change_request=merge
        with self.assertRaises(RuntimeError):d.accept_once(self.bot,1,root,'claude',lambda *a:self.fail('started'))
        self.assertEqual(self.bot.issue['labels'],['RE-Design'])

    def test_without_a_designer_branch_acceptance_starts_nothing(self):
        root,git=self.git_project()
        self.bot.issue['labels']=['RE-Ausarbeitung-bestaetigt']
        self.bot.events=[{'id':8,'label':{'name':'RE-Ausarbeitung-bestaetigt'},'action':'add','user':{'id':20},'created_at':'2026-12-22T21:00:00Z'}]
        self.assertFalse(d.accept_once(self.bot,1,root,'claude',lambda *a:self.fail('started'))['started'])

    def test_merging_the_design_pull_request_lets_the_analyst_align_the_concept(self):
        self.bot.issue['labels']=['RE-Design'];started=[]
        start=lambda iid,event,mode:started.append((iid,event,mode)) or True
        self.assertTrue(d.merged_once(self.bot,'claude/re-design-1-5',None,start,check=True)['would_start'])
        answer=d.merged_once(self.bot,'claude/re-design-1-5','abc123',start)
        self.assertEqual(started,[(1,'abc123','concept-sync'),(1,'abc123','junior'),(1,'abc123','ui')]);self.assertTrue(answer['ok'])
        self.assertEqual(self.bot.issue['labels'],['RE-Ausarbeitung-bestaetigt'])  # a merge by hand accepts too
        self.bot.issue['labels']=['RE-Design']
        self.assertFalse(d.merged_once(self.bot,'claude/factory-update-1234',None,start)['started'])
        self.bot.issue['labels']=['RE-Analyse']
        self.assertFalse(d.merged_once(self.bot,'claude/re-design-1-5','abc123',start)['started'])
        self.assertEqual(len(started),3)
        prompt=d.concept_sync_prompt(self.bot,1,'abc123','run','/f','helper','access','main')
        self.assertIn('festgeschrieben',prompt);self.assertIn('Die PBIs selbst änderst du nicht',prompt)
        self.assertIn('Konzeptfolge für den Analysten',prompt)

    def test_dispatcher_pushes_the_designer_branch_and_opens_its_pull_request(self):
        self.approved();root,git=self.git_project()
        d.setup(self.path,self.bot.project['web_url']);d.reserve(self.path,1,5,design=True)
        requests=[];seen={}
        def change_request(branch,base,title,body):
            requests.append((branch,base,title,body));return 'https://example.test/pull/7'
        self.bot.change_request=change_request
        class FakeProcess:
            returncode=0
            def communicate(self,prompt):seen['prompt']=prompt.decode()
            def poll(self):return 0
        with patch.object(d,'start_process',return_value=FakeProcess()):
            self.assertTrue(d.launch(self.path,self.bot,1,5,root,Path('/analyst_source.py'),Path(self.temp.name)/'trees',
                                     from_config=True,engine='claude',mode='design'))
        origin=Path(self.temp.name)/'origin'
        self.assertIn(b'claude/re-design-1-5',git(origin,'branch','--list','claude/re-design-1-5'))
        self.assertEqual(requests[0][:2],('claude/re-design-1-5','main'))
        self.assertIn('Issue #1',requests[0][2]);self.assertIn('festgeschrieben',requests[0][3])
        self.assertIn('https://example.test/pull/7',seen['prompt'])
        self.assertIn('du legst keinen an',seen['prompt'])

    def test_designer_records_the_approved_state_and_works_on_its_own_branch(self):
        self.approved();root,git=self.git_project()
        d.setup(self.path,self.bot.project['web_url']);d.reserve(self.path,1,5,design=True)
        seen={}
        class FakeProcess:
            returncode=0
            def communicate(self,prompt):seen['prompt']=prompt.decode()
            def poll(self):return 0
        with patch.object(d,'start_process',return_value=FakeProcess()):
            ok=d.launch(self.path,self.bot,1,5,root,Path('/analyst_source.py'),Path(self.temp.name)/'trees',
                        from_config=True,engine='claude',mode='design')
        self.assertTrue(ok)
        row=d.activity.snapshot(self.path)['runs'][0]
        folder=Path(row['workspace'])
        self.assertEqual(row['role'],'Requirements Designer')
        self.assertEqual(git(folder,'branch','--show-current').decode().strip(),'claude/re-design-1-5')
        self.assertEqual(self.bot.issue['labels'],['RE-Design'])
        snapshot=(folder/'freigaben/feature-1-5.md').read_text()
        self.assertIn('Ziel: Retouren online in 14 Tagen.',snapshot)
        self.assertIn('version-1',snapshot)
        self.assertEqual(git(folder,'status','--porcelain'),b'')  # snapshot is committed
        self.assertIn('Issue-Version version-1',row['input_ref'])
        self.assertIn('frage nicht erneut nach Erlaubnis',seen['prompt'])
        self.assertIn(d.CONSULT_QUESTION,seen['prompt'])

    def dialog(self,comments,labels=('RE-Design',)):
        from factory_source.model import Actor,Contribution,question_ids
        me=Actor(id='10',name='bot',kind='bot',is_self=True);re_=Actor(id='20',name='re',kind='human',is_self=False)
        self.bot.issue['labels']=list(labels)
        self.bot.contributions=lambda iid:[Contribution(id=str(i),author=me if who=='bot' else re_,
                                                        created_at=f'2026-12-19T20:{i:02d}:00Z',body=body,
                                                        question_ids=question_ids(body))
                                           for i,(who,body) in enumerate(comments)]

    def test_designer_question_starts_analyst_and_answer_starts_designer(self):
        question=f'{d.CONSULT_QUESTION}\nD1.1: Gilt die Frist auch für Gutscheine?'
        answer=f'{d.CONSULT_ANSWER}\nD1.1: Nein, siehe Regel R3.'
        started=[]
        def start(iid,event,mode):started.append((event,mode));return True
        self.dialog([('bot',question)])
        self.assertEqual(d.consult_once(self.bot,1,start)['mode'],'consult')
        self.dialog([('bot',question),('bot',answer)])
        self.assertEqual(d.consult_once(self.bot,1,start)['mode'],'design-answer')
        self.assertEqual(started,[('0','consult'),('1','design-answer')])

    def test_bot_dialog_only_in_design_and_only_for_marked_bot_comments(self):
        question=f'{d.CONSULT_QUESTION}\nD1.1: Gilt die Frist auch für Gutscheine?'
        never=lambda *a:self.fail('started')
        self.dialog([('bot',question)],labels=('RE-Analyse',))
        self.assertFalse(d.consult_once(self.bot,1,never)['started'])
        self.dialog([('bot','PBIs liegen unter pbis/feature-1/.')])
        self.assertFalse(d.consult_once(self.bot,1,never)['started'])

    def test_a_comment_of_the_re_in_design_starts_a_revision_of_the_designer(self):
        started=[]
        def start(iid,event,mode):started.append((event,mode));return True
        self.dialog([('bot','PBIs liegen unter pbis/feature-1/.'),('re','PBI-1-03 bitte in den Erfassungsschritt ziehen.')])
        self.assertEqual(d.consult_once(self.bot,1,start)['mode'],'design-review')
        self.assertEqual(started,[('1','design-review')])
        self.dialog([('bot','PBIs liegen unter pbis/feature-1/.'),('re','  ')])
        self.assertFalse(d.consult_once(self.bot,1,lambda *a:self.fail('started'))['started'])
        self.dialog([('bot','x'),('re','Bitte anders schneiden.')],labels=('RE-Analyse',))
        self.assertFalse(d.consult_once(self.bot,1,lambda *a:self.fail('started'))['started'])

    def test_review_prompt_asks_for_revision_and_explains_acceptance(self):
        prompt=d.designer_prompt(self.bot,1,'e1','run','/f','helper','access',None,review=True)
        self.assertIn('Überarbeitung deiner Ausarbeitung',prompt)
        self.assertIn('setzt er RE-Ausarbeitung-bestaetigt',prompt)
        self.assertIn('Tätigkeitspfads',prompt)
        self.assertIn('Bulletliste zum Abhaken',prompt)

    def test_bot_dialog_stops_after_max_rounds_without_a_person(self):
        question=f'{d.CONSULT_QUESTION}\nD1.1: ?';answer=f'{d.CONSULT_ANSWER}\nD1.1: !'
        rounds=[('bot',question),('bot',answer)]*d.MAX_ROUNDS
        never=lambda *a:self.fail('started')
        self.dialog(rounds+[('bot',question)])
        self.assertIn('RE einbeziehen',d.consult_once(self.bot,1,never)['reason'])
        # A person writing in between resets the count.
        self.dialog(rounds+[('re','Weiter so.'),('bot',question)])
        self.assertTrue(d.consult_once(self.bot,1,lambda *a:True)['started'])

    def test_designer_continues_on_its_branch_after_the_analysts_answer(self):
        root,git=self.git_project('claude/re-design-1-5')
        d.setup(self.path,self.bot.project['web_url'])
        self.bot.issue['labels']=['RE-Design']
        self.bot.phase=lambda *a:self.fail('phase must not change')
        seen={}
        class FakeProcess:
            returncode=0
            def communicate(self,prompt):seen['prompt']=prompt.decode()
            def poll(self):return 0
        with patch.object(d,'start_process',return_value=FakeProcess()):
            ok=d.launch(self.path,self.bot,1,'42',root,Path('/analyst_source.py'),Path(self.temp.name)/'trees',
                        from_config=True,engine='claude',mode='design-answer')
        self.assertTrue(ok)
        row=d.activity.snapshot(self.path)['runs'][0]
        self.assertEqual(git(Path(row['workspace']),'branch','--show-current').decode().strip(),'claude/re-design-1-5')
        self.assertIn('Der Analyst hat deine Rückfrage beantwortet',seen['prompt'])

    # --- hints of the Integrator (DEC-020) -----------------------------------

    def hint(self,to=None,id='I1.1'):
        return f'{to or d.integrator.dialog.HINT_DESIGNER}\n{id}: Rolle heißt anders als in #3.'

    def test_hint_reopens_an_accepted_feature_for_the_designer(self):
        self.dialog([('bot','Fertig.'),('bot',self.hint())],labels=('RE-Ausarbeitung-bestaetigt',))
        answer=d.consult_once(self.bot,1,lambda *a:True)
        self.assertEqual((answer['mode'],answer['event']),('design-change','1'))
        self.assertEqual(d.MODES['design-change'][2],'RE-Design')

    def test_analyst_works_on_hints_before_the_designer(self):
        analyst=self.hint(d.integrator.dialog.HINT_ANALYST,'I1.1');designer=self.hint(id='I1.2')
        labels=('RE-Ausarbeitung-bestaetigt',)
        self.dialog([('bot',designer),('bot',analyst)],labels=labels)
        self.assertEqual(d.consult_once(self.bot,1,lambda *a:True)['mode'],'concept-change')
        self.dialog([('bot',designer),('bot',analyst),('bot','- **I1.1**: angeglichen.')],labels=labels)
        self.assertEqual(d.consult_once(self.bot,1,lambda *a:True)['mode'],'design-change')
        self.dialog([('bot',designer),('bot',analyst),('bot','I1.1: angeglichen.\nI1.2: AK angepasst.')],labels=labels)
        self.assertFalse(d.consult_once(self.bot,1,lambda *a:self.fail('started'))['started'])

    def test_comment_of_a_person_on_an_accepted_feature_still_starts_nothing(self):
        self.dialog([('bot','Fertig.'),('re','Danke!')],labels=('RE-Ausarbeitung-bestaetigt',))
        self.assertFalse(d.consult_once(self.bot,1,lambda *a:self.fail('started'))['started'])

    def test_integrator_comments_do_not_hide_an_open_question_or_answer(self):
        question=f'{d.CONSULT_QUESTION}\nD1.1: Gilt die Frist auch für Gutscheine?'
        for extra in (self.hint(),f'{d.CHECK_NOTE}\nKein Handlungsbedarf.'):
            self.dialog([('bot',question),('bot',extra)])
            self.assertEqual(d.consult_once(self.bot,1,lambda *a:True)['mode'],'consult')
            self.dialog([('bot','F1.1: Welche Frist gilt?'),('re','F1.1: 14 Tage'),('bot',extra)],labels=('RE-Analyse',))
            self.assertEqual(d.answer_once(self.bot,1,lambda *a:True)['event'],'1')

    def test_hint_to_the_analyst_starts_him_during_analysis(self):
        self.dialog([('bot','F1.1: Welche Frist gilt?'),('bot',self.hint(d.integrator.dialog.HINT_ANALYST))],labels=('RE-Analyse',))
        self.assertTrue(d.answer_once(self.bot,1,lambda *a:True)['started'])
        self.dialog([('bot',self.hint())],labels=('RE-Analyse',))
        self.assertFalse(d.answer_once(self.bot,1,lambda *a:self.fail('started'))['started'])

    def test_unanswered_hint_is_not_tried_forever(self):
        labels=('RE-Ausarbeitung-bestaetigt',)
        self.dialog([('bot',self.hint())]+[('bot','Fertig, Hinweis-ID vergessen.')]*d.MAX_ROUNDS,labels=labels)
        self.assertFalse(d.consult_once(self.bot,1,lambda *a:self.fail('started'))['started'])
        self.dialog([('bot',self.hint(id=f'I{n}.1')) for n in range(1,d.MAX_ROUNDS+2)],labels=labels)
        self.assertFalse(d.consult_once(self.bot,1,lambda *a:self.fail('started'))['started'])

    def merged_design(self):
        """A project whose designer branch was merged into main with a merge commit."""
        root,git=self.git_project();origin=Path(self.temp.name)/'origin'
        who=('-c','user.name=Test','-c','user.email=test@example.test')
        git(origin,'checkout','-q','-b','claude/re-design-1-5')
        git(origin,*who,'commit','--allow-empty','-m','PBIs')
        git(origin,'checkout','-q','main')
        git(origin,*who,'merge','--no-ff','-m','Merge','claude/re-design-1-5')
        return root,git

    def test_change_of_a_merged_elaboration_starts_on_a_fresh_branch(self):
        root,git=self.merged_design()
        d.setup(self.path,self.bot.project['web_url']);self.bot.issue['labels']=['RE-Ausarbeitung-bestaetigt']
        seen={}
        class FakeProcess:
            returncode=0
            def communicate(self,prompt):seen['prompt']=prompt.decode()
            def poll(self):return 0
        with patch.object(d,'start_process',return_value=FakeProcess()):
            self.assertTrue(d.launch(self.path,self.bot,1,'77',root,Path('/analyst_source.py'),Path(self.temp.name)/'trees',
                                     from_config=True,engine='claude',mode='design-change'))
        folder=Path(d.activity.snapshot(self.path)['runs'][0]['workspace'])
        self.assertEqual(git(folder,'branch','--show-current').decode().strip(),'claude/re-design-1-77')
        self.assertEqual(git(folder,'rev-parse','HEAD'),git(root,'rev-parse','origin/main'))
        self.assertEqual(self.bot.issue['labels'],['RE-Design'])
        self.assertIn('Der Integrator hat eine Folge',seen['prompt'])

    def accepted_while_the_designer_worked(self):
        """The acceptance label is set, its run was replaced, and the Designer's last comment follows."""
        root,git=self.git_project();origin=Path(self.temp.name)/'origin'
        git(origin,'checkout','-q','-b','claude/re-design-1-5')
        git(origin,'-c','user.name=Test','-c','user.email=test@example.test','commit','--allow-empty','-m','PBIs')
        git(origin,'checkout','-q','main')
        self.bot.issue['labels']=['RE-Ausarbeitung-bestaetigt']
        self.bot.events=[{'id':8,'label':{'name':'RE-Ausarbeitung-bestaetigt'},'action':'add','user':{'id':20},'created_at':'2026-12-22T21:00:00Z'}]
        return root,git,origin

    def test_a_comment_catches_up_on_a_replaced_acceptance(self):
        root,git,origin=self.accepted_while_the_designer_worked()
        merges=[];started=[]
        self.bot.contributions=lambda iid:[]
        self.bot.change_request=lambda *a:'url'
        def merge(branch,base):
            merges.append(branch)
            git(origin,'-c','user.name=Test','-c','user.email=test@example.test','merge','--no-ff','-m','Merge',branch);return 'url'
        self.bot.merge_change_request=merge
        start=lambda iid,event,mode:started.append((iid,event,mode)) or True
        consult=lambda check=False:d.consult_once(self.bot,1,start,check,lambda check:d.accept_missed(self.bot,1,root,'claude',start,check))
        for labels in (['RE-Ausarbeitung-bestaetigt'],['RE-Design','RE-Ausarbeitung-bestaetigt']):
            self.bot.issue['labels']=labels
            self.assertTrue(consult(check=True)['would_start'])
        self.assertEqual((merges,started),([],[]))
        self.assertTrue(consult()['ok'])
        self.assertEqual((merges,started),(['claude/re-design-1-5'],[(1,8,'concept-sync'),(1,8,'junior'),(1,8,'ui')]))
        # later comments find the elaboration merged
        self.assertIn('bereits gemergt',consult()['reason'])
        self.assertEqual(len(started),3)

    def test_an_acceptance_set_by_the_bot_is_not_caught_up(self):
        root,_,_=self.accepted_while_the_designer_worked()
        self.bot.events[0]['user']={'id':self.bot.user['id']}
        self.bot.merge_change_request=lambda *a:self.fail('merged')
        never=lambda *a:self.fail('started')
        self.assertFalse(d.accept_missed(self.bot,1,root,'claude',never)['started'])

    def test_accepting_again_without_changes_needs_no_new_request(self):
        root,_=self.merged_design()
        self.bot.issue['labels']=['RE-Design','RE-Ausarbeitung-bestaetigt']
        self.bot.events=[{'id':8,'label':{'name':'RE-Ausarbeitung-bestaetigt'},'action':'add','user':{'id':20},'created_at':'2026-12-22T21:00:00Z'}]
        self.bot.change_request=lambda *a:self.fail('request opened')
        self.assertTrue(d.accept_once(self.bot,1,root,'claude',lambda *a:True)['ok'])
        self.assertEqual(self.bot.issue['labels'],['RE-Ausarbeitung-bestaetigt'])

class StartProcessTests(unittest.TestCase):
    def test_engine_gets_input_before_the_prompt_is_ready(self):
        first_line='import sys;print(repr(sys.stdin.readline()),flush=True);print(sys.stdin.read())'
        process=d.start_process([sys.executable,'-c',first_line],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        self.assertEqual(process.stdout.readline().strip(),b"'\\n'")  # nothing sent by the caller yet
        self.assertEqual(process.communicate(b'Auftrag')[0].strip(),b'Auftrag')

    def test_engine_that_ends_at_once_keeps_its_exit_code(self):
        process=d.start_process([sys.executable,'-c','raise SystemExit(3)'],stdin=subprocess.PIPE)
        process.communicate(b'Auftrag')
        self.assertEqual(process.returncode,3)


if __name__=='__main__':unittest.main()

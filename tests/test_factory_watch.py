"""The local starter with a real git repository, but without inference and without a real source."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0,str(SCRIPTS))
import factory_dispatch as d
import factory_watch as w
d.source_package()
from factory_source.model import Actor,Contribution,question_ids

BOT=Actor('10','Bot','bot',True)
RE=Actor('20','Anna','human')
START='2026-12-15T11:00:00+00:00'
IDENTITY=('-c','user.name=Test','-c','user.email=test@example.test')


class Source:
    """An issue tracker in memory; every change moves updated_at like the real ones do."""
    prefix='projects/7/'
    project={'id':7,'web_url':'https://gitlab.example.test/g/p','default_branch':'main'}
    user={'id':10}

    def __init__(self):self.issues,self.events,self.talk,self.clock,self.merges={}, {}, {}, 0,[]

    def tick(self):
        self.clock+=1
        return f'2026-12-16T{self.clock//60:02}:{self.clock%60:02}:00Z'

    def add(self,iid,assignee='anna'):
        self.issues[iid]={'iid':iid,'project_id':7,'state':'opened','labels':[],'updated_at':self.tick(),'title':f'Feature {iid}',
                          'description':'Text','assignees':[{'username':assignee}] if assignee else []}
        self.events[iid],self.talk[iid]=[],[]

    def label(self,iid,name,user=20):
        at=self.tick();self.issues[iid].update(labels=[name],updated_at=at)
        self.events[iid].append({'id':100+self.clock,'label':{'name':name},'action':'add','user':{'id':user},'created_at':at})

    def say(self,iid,author,body):
        at=self.tick();self.issues[iid]['updated_at']=at
        self.talk[iid].append(Contribution(f'c{self.clock}',author,at,body,None,question_ids(body)))
        return {'id':f'c{self.clock}'}

    def call(self,method,endpoint):
        if 'resource_label_events' in endpoint:return self.events[int(endpoint.split('/')[3])]
        label=endpoint.split('labels=')[1].split('&')[0]
        return [i for i in self.issues.values() if label in i['labels']]
    def open_issues(self):return [dict(i) for i in self.issues.values()]
    def show(self,iid):return dict(self.issues[iid])
    def issue_path(self,iid):return self.prefix+f'issues/{iid}'
    def contributions(self,iid):return list(self.talk[iid])
    def write(self,iid,kind,body):return self.say(iid,BOT,body)
    def phase(self,iid,name,expected):
        if self.issues[iid]['labels']!=[name]:self.label(iid,name,user=10)
    def change_request(self,branch,base,title,body):return 'url'
    def merge_change_request(self,branch,base):self.merges.append(branch);self.merge(branch);return 'url'


class Project(unittest.TestCase):
    """A project folder with its remote, the issue tracker above and a starter whose AI is a function."""
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.temp=Path(temp.name)
        self.path=self.temp/'journal.sqlite3';self.source=Source();self.source.merge=self.merge
        self.origin=self.temp/'origin.git';self.root=self.temp/'project'
        subprocess.check_call(['git','init','-q','--bare','-b','main',str(self.origin)])
        subprocess.check_call(['git','clone','-q',str(self.origin),str(self.root)],stderr=subprocess.DEVNULL)
        for key,value in (('user.name','Bot'),('user.email','bot@example.test')):self.git(self.root,'config',key,value)
        self.git(self.root,'commit','-q','--allow-empty','-m','Initial');self.git(self.root,'push','-q','origin','main')
        d.setup(self.path,self.source.project['web_url'])
        self.said=[];self.prompts=[]

    def git(self,root,*args):return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.PIPE,text=True).strip()

    def merge(self,branch):
        """What the code host does when a request is merged."""
        self.git(self.root,'fetch','-q','origin');clone=self.temp/f'merge-{len(self.source.merges)}'
        subprocess.check_call(['git','clone','-q',str(self.origin),str(clone)])
        self.git(clone,*IDENTITY,'merge','-q','--no-ff','-m','Merge',f'origin/{branch}');self.git(clone,'push','-q','origin','main')

    def starter(self,work,person='anna',integrate=None):
        """`work(folder,prompt)` plays the AI; it returns the exit code."""
        def run_worker(path,run_id,role,engine,folder,prompt,log,begin,command=None,hosts=(),measure=None):
            begin();self.prompts.append((role,prompt))
            if work(Path(folder),prompt):raise ValueError('Prozess fehlgeschlagen')
        patcher=patch.object(d,'run_worker',side_effect=run_worker);patcher.start();self.addCleanup(patcher.stop)
        def launch_step(iid,event,mode,start,resume):
            if mode=='junior':return True
            if mode=='ui':return d.launch_ui(self.source,iid,event,self.root,start)
            ok=d.launch(self.path,self.source,iid,event,self.root,Path('/helper.py'),self.temp/'trees',from_config=True,mode=mode,resume=resume)
            if ok:d.keep_branch(d.run_folder(self.path,iid,mode))
            return ok
        starter=d.watcher(self.path,self.source,self.root,'codex',START,person,launch_step,integrate)
        starter.say=self.said.append
        w.recover(self.path)
        return starter

    def roles(self):return [role for role,_ in self.prompts]

    def commit(self,folder,name):
        (folder/name).write_text(name);self.git(folder,'add','.');self.git(folder,'commit','-q','-m',name)


class WatchTests(Project):
    def test_a_feature_runs_from_entry_to_acceptance_without_a_server(self):
        source=self.source;source.add(1);source.label(1,'RE-Eingang')
        def work(folder,prompt):
            n=len(self.prompts);self.commit(folder,f'step{n}.md')
            source.say(1,BOT,{1:'F1.1: Welche Farbe?',2:'Stand',3:d.CONSULT_QUESTION+'\nD1.1: Wie?',4:d.CONSULT_ANSWER+'\nD1.1: So.',
                              5:'Fertig.',6:d.ALIGNED}[n])
            if n==2:source.label(1,'RE-Umfang-zur-Sichtung',user=10)
        starter=self.starter(work)
        self.assertTrue(starter.round());self.assertFalse(starter.round())  # waits for the RE
        source.say(1,RE,'F1.1: rot')
        self.assertTrue(starter.round());self.assertFalse(starter.round())
        source.label(1,'RE-Umfang-bestaetigt')
        for _ in range(3):self.assertTrue(starter.round())                  # designer, analyst, designer
        self.assertFalse(starter.round())
        source.label(1,'RE-Ausarbeitung-bestaetigt')
        self.assertTrue(starter.round());self.assertFalse(starter.round())
        designer,analyst='Requirements Designer','Analyst'
        self.assertEqual(self.roles(),[analyst,analyst,designer,analyst,designer,analyst])
        self.assertEqual(len(source.merges),1)
        # every round continued the branch of the round before, although all worktrees are on one machine
        self.git(self.root,'fetch','-q','origin')
        self.assertIn('step5.md',self.git(self.root,'ls-tree','--name-only','origin/main'))
        analyst_branch=d.existing_branch(self.root,'codex/re-feature-1-')
        files=self.git(self.root,'ls-tree','--name-only',f'origin/{analyst_branch}').split()
        self.assertTrue({'step1.md','step2.md','step4.md','step6.md'}<=set(files),files)
        # a restart, even one with an empty memory, repeats nothing
        self.assertFalse(self.starter(work).round())

    def test_only_issues_of_this_person_are_touched(self):
        for iid,assignee in ((1,'anna'),(2,'ben'),(3,None)):
            self.source.add(iid,assignee);self.source.label(iid,'RE-Eingang')
        starter=self.starter(lambda *_:0,person='Anna')
        starter.round();starter.round()
        self.assertEqual([i for i in self.source.issues if self.source.issues[i]['labels']==['RE-Analyse']],[1])
        self.assertEqual(sum('#3 wartet' in text for text in self.said),1)
        everyone=self.starter(lambda *_:0,person=w.EVERYONE);everyone.round()
        self.assertEqual({i['labels'][0] for i in self.source.issues.values()},{'RE-Analyse'})

    def test_a_run_that_was_cut_off_continues_in_its_worktree(self):
        source=self.source;source.add(1);source.label(1,'RE-Eingang')
        def cut_off(folder,prompt):(folder/'draft.md').write_text('halb fertig');raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):self.starter(cut_off).round()
        self.assertEqual(source.issues[1]['labels'],['RE-Analyse'])  # the label alone would start nothing any more
        found=[]
        def work(folder,prompt):found.append((folder/'draft.md').read_text());self.commit(folder,'fertig.md');source.say(1,BOT,'F1.1: ?')
        starter=self.starter(work)
        self.assertTrue(starter.round());self.assertFalse(starter.round())
        self.assertEqual(found,['halb fertig'])
        self.assertIn('unterbrochenen Lauf',self.prompts[-1][1])
        self.assertNotIn('unterbrochenen Lauf',self.prompts[0][1])

    def test_a_killed_starter_leaves_no_run_open(self):
        self.source.add(1);self.source.label(1,'RE-Umfang-bestaetigt')
        starter=self.starter(lambda *_:0)
        with patch.object(d,'close_failed_run'),patch.object(w,'end'):  # nothing was written down any more
            with patch.object(d,'run_worker',side_effect=lambda p,run_id,r,e,f,pr,log,begin,c=None,hosts=(),measure=None:begin() or (_ for _ in ()).throw(KeyboardInterrupt)):
                with self.assertRaises(KeyboardInterrupt):starter.round()
        self.assertEqual(d.activity.snapshot(self.path)['runs'][0]['status'],'running')
        d.close_cut_off_runs(self.path)
        self.assertEqual(d.activity.snapshot(self.path)['runs'][0]['status'],'failed')
        approval=self.source.events[1][0]['id']
        self.assertTrue(self.starter(lambda f,p:self.source.say(1,BOT,'Fertig.') and 0).round())
        self.assertIn(f'freigaben/feature-1-{approval}.md',self.prompts[-1][1])  # still the state approved at first

    def test_failed_runs_are_repeated_later_but_not_forever(self):
        self.source.add(1);self.source.label(1,'RE-Eingang');self.source.add(2);self.source.label(2,'RE-Eingang')
        starter=self.starter(lambda folder,_:1 if '-1-analyse' in str(folder) else 0)
        starter.round();starter.round()
        self.assertEqual(len(self.prompts),2)  # the other feature is not held up, the failed one waits
        with patch.object(w,'RETRY_AFTER',w.timedelta(0)):
            for _ in range(5):starter.round()
        self.assertEqual(len(self.prompts),1+w.MAX_ATTEMPTS)
        self.assertTrue(any('ohne Erfolg' in text for text in self.said))
        self.starter(lambda *_:0).round()  # a restart gives it a fresh chance
        self.assertEqual(len(self.prompts),2+w.MAX_ATTEMPTS)

    def test_an_interrupted_step_is_dropped_when_the_feature_moved_on(self):
        self.source.add(1);self.source.label(1,'RE-Eingang')
        def cut_off(*_):raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):self.starter(cut_off).round()
        self.source.label(1,'RE-Umfang-zur-Sichtung')
        self.assertFalse(self.starter(lambda *_:self.fail('started')).round())

    def accepted(self):
        self.source.add(1);folder=self.temp/'design'
        subprocess.check_call(['git','clone','-q',str(self.origin),str(folder)])
        self.git(folder,'checkout','-q','-b','codex/re-design-1-5')
        self.git(folder,*IDENTITY,'commit','-q','--allow-empty','-m','PBIs');self.git(folder,'push','-q','origin','HEAD')
        self.source.label(1,'RE-Ausarbeitung-bestaetigt')

    def test_a_refused_merge_is_explained_in_the_issue_once(self):
        self.accepted()
        def refuse(*_):raise ValueError('Das Projekt verlangt eine Freigabe.')
        self.source.merge=refuse
        starter=self.starter(lambda *_:self.fail('started'))
        for _ in range(3):starter.round()
        self.assertEqual(self.source.issues[1]['labels'],['RE-Design'])
        comments=[c.body for c in self.source.talk[1]]
        self.assertEqual(len(comments),1);self.assertIn('verlangt eine Freigabe',comments[0])

    def test_alignment_follows_even_if_the_machine_stopped_right_after_the_merge(self):
        self.accepted()
        starter=self.starter(lambda *_:0)
        with patch.object(d,'after_acceptance',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):starter.round()
        starter=self.starter(lambda *_:self.source.say(1,BOT,d.ALIGNED) and 0)
        self.assertTrue(starter.round());self.assertFalse(starter.round())
        self.assertEqual((len(self.source.merges),self.roles()),(1,['Analyst']))

    def test_an_acceptance_already_worked_on_elsewhere_is_left_alone(self):
        self.accepted();self.source.say(1,BOT,d.ALIGNED)
        self.assertFalse(self.starter(lambda *_:self.fail('started')).round())

    def test_the_integrator_looks_only_after_something_changed(self):
        self.source.add(1);self.source.label(1,'RE-Design');calls=[]
        starter=self.starter(lambda *_:0,integrate=lambda:calls.append(1))
        for _ in range(3):starter.round()
        self.assertEqual(len(calls),1)
        self.source.say(1,BOT,'Neu');starter.round()
        self.assertEqual(len(calls),2)

    def test_one_broken_issue_does_not_stop_the_others(self):
        for iid in (1,2):self.source.add(iid);self.source.label(iid,'RE-Analyse');self.source.say(iid,RE,'F1.1: ja')
        read=self.source.contributions
        def contributions(iid):
            if iid==1:raise OSError('kaputt')
            return read(iid)
        self.source.contributions=contributions
        self.assertTrue(self.starter(lambda *_:0).round())
        self.assertIn('Issue #1: kaputt',self.said)

    def test_the_command_runs_steps_and_refuses_a_second_starter(self):
        self.source.add(1);self.source.label(1,'RE-Eingang')
        self.git(self.root,'remote','set-url','--push','origin',str(self.origin))
        self.starter(lambda folder,_:self.commit(folder,'a.md'))  # installs the fake AI
        url=str(self.origin)
        bound=(self.source,Path('/helper.py'),self.source.project['web_url'],url,ValueError,True,'codex')
        command=['--project-root',str(self.root),'--worktrees-root',str(self.temp/'trees'),'--assignee','anna','--integrator','watch']
        second=[]
        def two_rounds(starter,interval,health):
            starter.round();second.append(d.main(command));starter.round();raise KeyboardInterrupt
        with patch.object(d,'connect',return_value=bound),patch.object(d.activity,'location',return_value=self.path),\
             patch.object(d.watching,'forever',side_effect=two_rounds),patch.object(d.watching,'stop_on_signal'),\
             patch.object(d,'setup',return_value={'enabled_at':START}):
            self.assertEqual(d.main(command),130)
        self.assertEqual((second,self.roles()),([2],['Analyst']))
        self.git(self.root,'fetch','-q','origin')
        self.assertTrue(d.existing_branch(self.root,'codex/re-feature-1-'))

    def test_whose_issues_must_be_known(self):
        self.assertEqual(d.person_of(self.root,'anna'),'anna')
        with self.assertRaisesRegex(ValueError,'--assignee'):d.person_of(self.root,None)


if __name__=='__main__':unittest.main()

"""The UI-Designer with a real git repository, but without inference: when he starts, and what an acceptance does."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_factory_watch import BOT,RE,START,Project,d
import factory_dialog as dialog
import factory_integrator as integrator
import factory_ui as ui

README='pbis/feature-1/README.md'
DRAFT='ui-design/entwuerfe/feature-1/'
NEEDED='# Übersicht\n\n## UI\n\nUI: nötig für PBI-1-01, weil eine Person dort Retouren annimmt.\n\n## Offen\n'


class NeedTests(unittest.TestCase):
    def need(self,text):
        with patch.object(ui,'pbi_folder',return_value='pbis'),patch.object(ui,'file_at',return_value=text):return ui.need('.','x',1)

    def test_reads_the_line_of_the_requirements_designer(self):
        for text,expected in ((NEEDED,'nötig'),('- **UI:** nicht nötig, weil nur das System prüft.','nicht nötig'),
                              ('UI: vorhanden, der Entwurf passt.','vorhanden'),('Das UI: nötig?',None),('## UI\n',None),(None,None)):
            self.assertEqual(self.need(text),expected,text)

    def test_the_designer_is_told_to_decide_and_the_re_to_confirm(self):
        text=d.UI_RULE.format(iid=7)
        self.assertIn('PBI-7-02',text);self.assertRegex(text,'UI: nicht nötig, weil')


class UiTests(Project):
    def setUp(self):
        super().setUp()
        self.steps=[]  # what each worker does, in order

    def save(self,folder,files):
        for name,text in files.items():
            target=folder/name
            if text is None:target.unlink();continue
            target.parent.mkdir(parents=True,exist_ok=True);target.write_text(text,encoding='utf-8')
        self.git(folder,'add','-A');self.git(folder,'commit','-q','-m','Stand')

    def play(self,*steps):
        """Each step is (files to commit, comment of the bot)."""
        self.steps+=steps
        def work(folder,prompt):
            files,comment=self.steps.pop(0)
            if files:self.save(folder,files)
            if comment:self.source.say(1,BOT,comment)
        return self.starter(work)

    def rounds(self,starter):
        while starter.round():pass
        self.assertEqual(self.steps,[])

    def designed(self,readme=NEEDED):
        """The Requirements Designer is done, the RE accepts."""
        source=self.source;source.add(1);source.label(1,'RE-Umfang-bestaetigt')
        self.rounds(self.play(({README:readme,'pbis/feature-1/PBI-1-01-annehmen.md':'PBI'},'Fertig.')))
        self.accept()

    def accept(self):self.source.label(1,d.ACCEPTED)
    def phase(self):return self.source.issues[1]['labels']

    def test_from_acceptance_to_the_accepted_prototype(self):
        self.designed()
        starter=self.play((None,d.ALIGNED),({DRAFT+'ablauf.html':'Skizze'},ui.UI_REPORT+'\nStufe 1'))
        self.rounds(starter)
        self.assertEqual((self.roles()[-1],self.phase()),(ui.ROLE,[ui.PHASE]))
        # a comment changes the sketches, the acceptance starts the prototype on the same branch
        self.steps.append(({DRAFT+'ablauf.html':'Skizze 2'},ui.UI_REPORT+'\nStufe 1'));self.source.say(1,RE,'Alles auf eine Seite.')
        self.rounds(starter);self.assertEqual(self.phase(),[ui.PHASE])
        self.steps.append(({DRAFT+ui.PROTOTYPE:'Prototyp',DRAFT+ui.CONSEQUENCES:'AK-1-01-01: Speichern ist nie gesperrt.'},ui.UI_REPORT+'\nStufe 2'))
        self.accept();self.rounds(starter)
        self.assertEqual((self.phase(),len(self.source.merges)),([ui.PHASE],1))
        # the second acceptance merges the draft; its consequences go to the Requirements Designer
        self.steps.append(({README:'UI: vorhanden, passt.',DRAFT+ui.CONSEQUENCES:None},'AK-1-01-01 geändert.'))
        self.accept();self.rounds(starter)
        self.assertEqual((self.roles()[-1],self.phase()),('Requirements Designer',['RE-Design']))
        self.assertTrue(self.source.merges[1].startswith('codex/re-ui-1-'))
        self.assertIn('Entscheidung RE aus dem UI-Entwurf',self.prompts[-1][1])
        # and after his last acceptance nothing starts again
        self.steps.append((None,d.ALIGNED));self.accept();self.rounds(starter)
        self.assertEqual((self.phase(),self.roles().count(ui.ROLE)),([d.ACCEPTED],3))
        self.assertFalse(self.starter(lambda *_:self.fail('started')).round())

    def test_the_command_watch_starts_every_role(self):
        """The whole way through main(): what a server does on GitHub, the local starter does alone."""
        source=self.source;source.add(1);source.add(2,assignee='ben')
        self.git(self.root,'remote','set-url','--push','origin',str(self.origin))
        ran=[]
        def run_worker(path,run_id,role,engine,folder,prompt,log,begin,command=None,hosts=(),measure=None):
            begin();task=measure.task;ran.append((role,task))
            if task=='junior':
                log.write_text(json.dumps({'type':'item.completed','item':{'type':'agent_message','text':'Was heißt Retoure?'}}))
            files,comment={
                'analyse':({'modell.md':'Entwurf'},'F1.1: Welche Farbe?'),
                'answer':({'modell.md':'Stand'},'Alles klar.'),
                'design':({README:NEEDED,'pbis/feature-1/PBI-1-01-annehmen.md':'PBI'},dialog.REACH_LABEL+' #2'),
                'concept-sync':(None,d.ALIGNED),'junior-findings':(None,d.JUNIOR_REVIEWED),
                'ui-design':({DRAFT+'ablauf.html':'Skizze'},ui.UI_REPORT+'\nStufe 1'),
                'integrate':(None,d.CHECK_NOTE)}.get(task,(None,None))
            if files:self.save(Path(folder),files)
            if comment:source.say(1,BOT,comment)
        acts=[lambda:source.label(1,'RE-Eingang'),lambda:source.say(1,RE,'F1.1: rot'),
              lambda:source.label(1,'RE-Umfang-bestaetigt'),self.accept]
        def forever(starter,interval,health):
            for act in acts:
                act()
                for _ in range(10):
                    if not starter.round():break
            raise KeyboardInterrupt
        bound=(source,Path('/helper.py'),source.project['web_url'],str(self.origin),ValueError,True,'codex')
        with patch.object(d,'connect',return_value=bound),patch.object(d.activity,'location',return_value=self.path),\
             patch.object(d,'run_worker',side_effect=run_worker),patch.object(d.watching,'stop_on_signal'),\
             patch.object(d.watching,'forever',side_effect=forever),patch.object(d,'setup',return_value={'enabled_at':START}):
            self.assertEqual(d.main(['--project-root',str(self.root),'--worktrees-root',str(self.temp/'trees'),
                                     '--assignee','anna','--integrator','watch']),130)
        tasks=[task for _,task in ran]
        self.assertEqual([t for t in tasks if t!='integrate'],
                         ['analyse','answer','design','concept-sync','junior','junior-findings','ui-design'])
        self.assertIn('integrate',tasks)
        self.assertEqual(self.phase(),[ui.PHASE])

    def test_without_need_nothing_starts(self):
        for readme in ('UI: nicht nötig, weil nur das System prüft.','Ältere Übersicht ohne Zeile'):
            with self.subTest(readme):
                self.setUp();self.designed(readme);self.rounds(self.play((None,d.ALIGNED)))
                self.assertEqual((ui.ROLE in self.roles(),self.phase()),(False,[d.ACCEPTED]))

    def test_not_while_a_question_reopened_the_feature(self):
        self.designed()
        def ask(folder,prompt):self.source.say(1,BOT,'F1.1: ?');self.source.label(1,'RE-Analyse',user=10)
        starter=self.starter(ask);starter.round();starter.round()
        self.assertEqual((ui.ROLE in self.roles(),self.phase()),(False,['RE-Analyse']))

    def drafted(self,files=None):
        self.designed()
        self.rounds(self.play((None,d.ALIGNED),(files or {DRAFT+ui.PROTOTYPE:'Prototyp'},ui.UI_REPORT)))

    def test_changed_pbis_need_a_new_draft_only_if_the_line_says_so(self):
        self.drafted();self.accept();self.rounds(self.starter(lambda *_:self.fail('started')))
        def due(files):
            clone=self.temp/f'change-{len(files)}-{next(iter(files.values()))[:6]}'
            subprocess.check_call(['git','clone','-q',str(self.origin),str(clone)])
            for key,value in (('user.name','T'),('user.email','t@example.test')):self.git(clone,'config',key,value)
            self.save(clone,files);self.git(clone,'push','-q','origin','main')
            return d.ui_step(self.source,self.root,1)
        self.assertIsNone(d.ui_step(self.source,self.root,1))
        self.assertEqual(due({'pbis/feature-1/PBI-1-01-annehmen.md':'anders'}),'ui-design')
        self.assertIsNone(due({README:'UI: vorhanden, passt.'}))

    def test_a_draft_that_touches_other_files_is_not_merged(self):
        self.drafted({DRAFT+ui.PROTOTYPE:'Prototyp','factory.md':'neu'});self.accept()
        self.rounds(self.starter(lambda *_:self.fail('started')))
        self.assertEqual((self.phase(),len(self.source.merges)),([ui.PHASE],1))
        self.assertIn('UI-Entwurf konnte nicht gemergt werden',self.source.talk[1][-1].body)
        self.assertIn('factory.md',self.source.talk[1][-1].body)
        # once repaired, the next acceptance still belongs to the draft, although the dispatcher wrote last
        with patch.object(ui,'foreign_files',return_value=[]):
            self.accept();self.rounds(self.starter(lambda *_:self.fail('started')))
        self.assertEqual((self.phase(),len(self.source.merges)),([d.ACCEPTED],2))

    def test_an_acceptance_from_before_the_draft_does_not_count_for_it(self):
        self.drafted();self.source.say(1,RE,'Feld fehlt.')
        def work(folder,prompt):
            self.accept();self.source.say(1,BOT,ui.UI_REPORT+'\nneuer Stand')
        self.rounds(self.starter(work))
        self.assertEqual((self.phase(),len(self.source.merges)),([ui.PHASE],1))
        self.assertIn('bevor der neue Stand',self.source.talk[1][-1].body)
        self.accept();self.rounds(self.starter(lambda *_:self.fail('started')))
        self.assertEqual(len(self.source.merges),2)

    def test_a_machine_that_stopped_after_the_merge_finishes_the_acceptance(self):
        self.drafted({DRAFT+ui.PROTOTYPE:'P',DRAFT+ui.CONSEQUENCES:'AK-1-01-01: neu.'});self.accept()
        with patch.object(d,'launch_ui',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):self.starter(lambda *_:0).round()
        self.rounds(self.play(({DRAFT+ui.CONSEQUENCES:None,README:'UI: vorhanden, passt.'},'Eingearbeitet.')))
        self.assertEqual((self.roles()[-1],len(self.source.merges)),('Requirements Designer',2))

    def test_a_hint_during_the_ui_design_reaches_the_designer(self):
        self.drafted();self.source.say(1,BOT,dialog.HINT_DESIGNER+'\nI1.1: Rolle heißt anders.')
        self.rounds(self.play(({'pbis/feature-1/PBI-1-01-annehmen.md':'neu'},'I1.1: geändert.')))
        self.assertEqual((self.roles()[-1],self.phase()),('Requirements Designer',['RE-Design']))
        # accepted again: the open draft is adapted on its branch
        self.steps+=[(None,d.ALIGNED),({DRAFT+ui.PROTOTYPE:'P2'},ui.UI_REPORT)]
        self.accept();self.rounds(self.play())
        self.assertEqual((self.roles()[-1],self.phase()),(ui.ROLE,[ui.PHASE]))

    def test_the_integrator_sees_effects_on_others_during_the_ui_design(self):
        self.drafted();self.source.say(1,BOT,ui.UI_REPORT+'\nBetrifft auch: #2')
        reason,sources=integrator.due(self.source,d.PHASES)
        self.assertEqual((reason,sources[0].reach),('Feature-übergreifende Arbeit',{2}))

    def test_a_comment_catches_up_on_a_ui_that_never_started(self):
        self.designed()
        with patch.object(d,'launch_ui',return_value=True):self.rounds(self.play((None,d.ALIGNED)))
        started=[];missed=lambda check:d.accept_missed(self.source,1,self.root,'codex',lambda *a:started.append(a[2]) or True,check)
        self.assertEqual(missed(True)['mode'],'ui-design');self.assertEqual(started,[])
        self.assertTrue(missed(False)['ok']);self.assertEqual(started,['ui-design'])


if __name__=='__main__':unittest.main()

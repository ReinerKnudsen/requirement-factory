"""When the Integrator runs, what it is told, and that it cannot run in circles."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import factory_dispatch as d
import factory_dialog as dialog
import factory_integrator as integrator
d.source_package()
from factory_source.model import Actor,Contribution

BOT=Actor(id='10',name='bot',kind='bot',is_self=True)
RE=Actor(id='20',name='re',kind='human',is_self=False)
DESIGN,ACCEPTED='RE-Design','RE-Ausarbeitung-bestaetigt'
NOTE=f'{dialog.CHECK_NOTE}\nKein Handlungsbedarf.'
CROSS='PBIs liegen bereit.\nBetrifft auch: #2, #3\nDie Rolle heißt jetzt anders.'


class Bot:
    project={'id':7,'web_url':'https://example.test/g/p','default_branch':'main'}
    def __init__(self,**features):
        """Bot(f1=(phase, [comments])); a comment of a person starts with 'RE: '."""
        self.features={int(k[1:]):v for k,v in features.items()}
        self.posted=[]
    def open_issues(self):
        return [{'iid':i,'title':f'Feature {i}','labels':[phase,'Kunde']} for i,(phase,_) in self.features.items()]
    def contributions(self,iid):
        return [Contribution(id=f'{iid}-{n}',author=RE if text.startswith('RE: ') else BOT,
                             created_at=f'2026-12-24T10:{n:02d}:00Z',body=text)
                for n,text in enumerate(self.features[iid][1])]
    def write(self,iid,kind,body,expected=None):
        self.posted.append((iid,body));self.features[iid][1].append(body)


class DueTests(unittest.TestCase):
    def due(self,**features):
        reason,sources=integrator.due(Bot(**features),d.PHASES)
        return bool(reason),{s.iid for s in sources}

    def test_cross_feature_work_starts_it_right_away(self):
        self.assertEqual(self.due(f1=(DESIGN,[CROSS])),(True,{1}))
        self.assertEqual(self.due(f1=(DESIGN,['PBIs liegen bereit.'])),(False,set()))

    def test_work_of_an_unapproved_scope_waits(self):
        self.assertEqual(self.due(f1=('RE-Analyse',[CROSS])),(False,set()))

    def test_finished_features_gather_until_the_regular_check(self):
        done=(ACCEPTED,['Fertig.'])
        self.assertEqual(self.due(f1=done,f2=done),(False,{1,2}))
        self.assertEqual(self.due(f1=done,f2=done,f3=done),(True,{1,2,3}))
        self.assertEqual(self.due(f1=done,f2=done,f3=(ACCEPTED,['Fertig.',NOTE])),(False,{1,2}))

    def test_seen_work_does_not_start_it_again(self):
        self.assertEqual(self.due(f1=(DESIGN,[CROSS,NOTE])),(False,set()))
        self.assertEqual(self.due(f1=(DESIGN,[CROSS,NOTE,CROSS])),(True,{1}))

    def test_it_waits_while_the_workers_are_busy(self):
        question=f'{d.CONSULT_QUESTION}\nD1.1: ?'
        hint=f'{dialog.HINT_DESIGNER}\nI1.1: AK angleichen.'
        for comments in ([CROSS,question],[CROSS,'RE: Bitte anders schneiden.'],[hint,CROSS]):
            self.assertEqual(self.due(f1=(DESIGN,comments)),(False,set()),comments)

    def test_worked_in_hint_is_checked_once_accepted(self):
        comments=[f'{dialog.HINT_DESIGNER}\nI1.1: AK angleichen.','I1.1: angeglichen.']
        self.assertEqual(self.due(f1=(DESIGN,comments)),(False,set()))
        self.assertEqual(self.due(f1=(ACCEPTED,comments)),(True,{1}))

    def test_rounds_without_a_person_are_limited(self):
        self.assertTrue(integrator.due(Bot(f1=(DESIGN,[CROSS,NOTE]*2+[CROSS])),d.PHASES)[1][0].last_round)
        rounds=[CROSS,NOTE]*dialog.MAX_ROUNDS+[CROSS]
        self.assertFalse(self.due(f1=(DESIGN,rounds))[0])
        self.assertTrue(self.due(f1=(DESIGN,rounds[:-1]+['RE: Einverstanden.',CROSS]))[0])
        self.assertTrue(self.due(f1=(ACCEPTED,rounds[:-1]+[f'{dialog.ALIGNED}\n{CROSS}']))[0])


class RunTests(unittest.TestCase):
    def test_run_covers_all_sources_and_leaves_a_note_everywhere(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);home=Path(temp.name)
        def git(root,*args):subprocess.run(['git','-C',str(root),*args],check=True,capture_output=True)
        origin=home/'origin';origin.mkdir();git(origin,'init','-b','main')
        git(origin,'-c','user.name=T','-c','user.email=t@example.test','commit','--allow-empty','-m','Initial')
        git(origin,'branch','claude/re-feature-1-5')
        git(home,'clone','-q',str(origin),str(home/'project'))
        path=home/'journal.sqlite3';bot=Bot(f1=(DESIGN,[CROSS]),f2=(ACCEPTED,['Fertig.']))
        d.setup(path,bot.project['web_url'])
        seen={}
        class FakeProcess:
            returncode=0
            def communicate(self,prompt):
                seen['prompt']=prompt.decode();bot.write(1,'comment',NOTE)
            def poll(self):return 0
        def start(reason,sources):
            return d.launch_integrator(path,bot,reason,sources,home/'project',Path('/analyst_source.py'),home/'trees',
                                       from_config=True,engine='claude')
        self.assertTrue(d.integrate_once(bot,start,check=True)['would_start'])
        with patch.object(d,'start_process',return_value=FakeProcess()):
            self.assertTrue(d.integrate_once(bot,start)['ok'])
        self.assertIn('laut Worker betroffen: #2, #3',seen['prompt'])
        self.assertIn('Du änderst keine Issue-Beschreibung',seen['prompt'])
        self.assertIn('dass keine Meldung verloren ging',seen['prompt'])
        self.assertEqual([i for i,_ in bot.posted],[1,2])  # the worker wrote in #1, the dispatcher in #2
        self.assertFalse(d.integrate_once(bot,start)['started'])
        run=d.activity.snapshot(path)['runs'][0]
        self.assertEqual((run['role'],run['status']),('Integrator','completed'))

    def test_failed_run_leaves_the_work_waiting(self):
        bot=Bot(f1=(DESIGN,[CROSS]))
        self.assertFalse(d.integrate_once(bot,lambda *a:False)['ok'])
        self.assertTrue(d.integrate_once(bot,lambda *a:True)['started'])


if __name__=='__main__':unittest.main()

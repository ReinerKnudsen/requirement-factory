"""Tests for the clarification UI: reading the dialog, personal access, HTTP layer, answer text."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / '.agents/skills/use-analyst/scripts'), str(ROOT / 'scripts')]
from factory_source import config, gitlab, registry  # noqa: E402
from factory_source.base import Connector  # noqa: E402
from factory_source.common import PHASES, AccessError, TokenRejected  # noqa: E402
from factory_source.model import Actor  # noqa: E402
from klaerung import dialog  # noqa: E402
from klaerung.access import Workspace, split_body  # noqa: E402
from factory_dialog import CHECK_NOTE, HINT_DESIGNER  # noqa: E402
from klaerung.entries import entries_of  # noqa: E402
from klaerung.chat import Answer, Chat, snapshot_files  # noqa: E402
from klaerung.phases import checked_step  # noqa: E402
from klaerung.server import create_server  # noqa: E402

REPO = 'https://github.com/acme/webshop'
BOT, RE = Actor('9', 're-analyst', 'human'), Actor('3', 'erika', 'human', is_self=True)


def talk(*entries):
    return [Connector.contribution(i, author, f'2026-12-18T09:{i:02d}:00Z', body) for i, (author, body) in enumerate(entries, 1)]


def read(phase, *entries, draft=''):
    result = dialog.read_dialog(talk(*entries), phase, draft)
    return result, {q['id']: q['open'] for q in result['questions']}, {a['id']: a['status'] for a in result['assumptions']}


class DialogTests(unittest.TestCase):
    ASKED = (BOT, 'F1.1: Woran erkennt ihr eine Retoure?\n\nAN-01: Jede Retoure hat eine Nummer.\nAN-02 (neu): Sie ist eindeutig.')

    def test_open_question_owns_its_assumptions(self):
        result, questions, assumptions = read('RE-Analyse', self.ASKED, (BOT, 'F1.2: Wer erfasst?'))
        self.assertEqual(questions, {'F1.1': True, 'F1.2': True})
        self.assertEqual(result['questions'][0]['assumptions'], ['AN-01', 'AN-02'])
        self.assertEqual(result['assumptions'][1]['text'], 'Sie ist eindeutig.')
        self.assertEqual((result['open'], result['current_from'], result['waiting_for_assistant']), (2, 0, False))

    def test_machine_account_is_recognised_although_it_looks_like_a_person(self):
        result, *_ = read('RE-Analyse', (Actor('4', 'max', 'human'), 'Bitte zügig.'), self.ASKED, (RE, 'F1.1: Nummer.'))
        self.assertEqual([c['assistant'] for c in result['contributions']], [False, True, False])

    def test_answers_as_people_write_them(self):
        cases = {'AN-01: bestätigt': 'bestätigt', 'AN1 und AN02 sind bestätigt. Der Rest kommt später.': 'bestätigt',
                 '- AN-01: abgelehnt, weil es zwei gibt': 'abgelehnt', 'AN-01 ist nicht bestätigt': 'abgelehnt',
                 'AN-01: geändert: Buchstaben, sonst bestätigt': 'geändert', 'AN-01 verstehe ich nicht': 'beantwortet',
                 'AN-01: Gilt nur im Inland. Alles andere bestätigt.': 'beantwortet'}
        for text, expected in cases.items():
            with self.subTest(text):
                self.assertEqual(read('RE-Analyse', self.ASKED, (RE, 'F1.1: ja\n' + text))[2]['AN-01'], expected)

    def test_several_ids_in_one_line_keep_their_own_answer(self):
        _, _, assumptions = read('RE-Analyse', self.ASKED, (RE, 'F1.1: AN-01 bestätigt, AN-02 - lieber je Jahr'))
        self.assertEqual(assumptions, {'AN-01': 'bestätigt', 'AN-02': 'beantwortet'})

    def test_assumptions_numbered_per_feature_next_to_older_ones(self):
        self.assertEqual([dialog.assumption_id(n) for n in ('3','12-3','12-103')],['AN-03','AN-12-03','AN-12-103'])
        self.assertEqual(dialog.mentions('AN-12-01, AN-12-02 bestätigt; AN-58: geändert: je Jahr'),
                         [('AN-12-01','bestätigt'),('AN-12-02','bestätigt'),('AN-58','geändert: je Jahr')])
        self.assertEqual(dialog.DEFINITION.search('- **AN-12-01 (neu)**: Je Retoure eine Kennung.')[1],'12-01')

    def test_unanswered_question_of_an_earlier_round_stays_visible(self):
        result, questions, _ = read('RE-Analyse', self.ASKED, (BOT, 'F1.2: Wer erfasst?'), (RE, 'F1.2: Der Kunde.'),
                                    (BOT, 'F2.1: Auch Gäste?'))
        self.assertEqual(questions, {'F1.1': True, 'F1.2': False, 'F2.1': True})
        self.assertEqual(result['current_from'], 0)

    def test_talk_among_the_assistants_and_replaced_reports_can_be_skipped(self):
        def protocol(*entries):
            return [c['id'] for c in read('RE-Design', self.ASKED, (RE, 'F1.1: ja'), *entries)[0]['contributions'] if c['protocol']]
        hint, note = (BOT, f'{HINT_DESIGNER}\nI1.1: AK angleichen.'), (BOT, f'**{CHECK_NOTE}**\nKein Befund.')
        self.assertEqual(protocol((BOT, 'Fertig.'), hint, note, (BOT, 'Überarbeitet.')), ['3', '4', '5'])
        self.assertEqual(protocol((BOT, 'Fertig.'), (BOT, 'Nachtrag.'), note), ['5'])
        self.assertEqual(protocol((BOT, 'Fertig.\nAN-12-01: Frist je Kunde.'), hint, (BOT, 'Überarbeitet.')), ['4'])
        self.assertEqual(protocol((BOT, 'Fertig.'), (RE, 'Bitte kürzer.'), hint, (BOT, 'Kürzer.')), ['5'])

    def test_deciding_all_assumptions_answers_the_question(self):
        self.assertEqual(read('RE-Analyse', self.ASKED, (RE, 'AN-01: bestätigt'))[1], {'F1.1': True})
        self.assertEqual(read('RE-Analyse', self.ASKED, (RE, 'AN-01: bestätigt'), (RE, 'AN-02: geändert: je Jahr'))[1], {'F1.1': False})
        # A question that only refers to an older assumption needs its own answer.
        self.assertEqual(read('RE-Analyse', self.ASKED, (BOT, 'F1.2: Wer vergibt sie (siehe AN-01)?'),
                              (RE, 'AN-01 und AN-02 bestätigt'))[1], {'F1.1': False, 'F1.2': True})

    def test_assumption_asked_again_is_open_again(self):
        entries = [self.ASKED, (RE, 'F1.1: ja\nAN-01: abgelehnt, weil zu eng')]
        self.assertEqual(read('RE-Analyse', *entries, (BOT, 'F2.1: Neu gefasst:\nAN-01: Eine Nummer je Paket.'))[2]['AN-01'], 'offen')
        self.assertEqual(read('RE-Analyse', *entries, (BOT, 'F2.1: Danke, AN-01 entfällt. Wer erfasst?'))[2]['AN-01'], 'abgelehnt')

    def test_a_mention_does_not_ask(self):
        change = '1. Rolle geändert. Quelle: #7 (AN-65), AK-01-01.\n- AN-01: war bereits bestätigt, hier ändert sich nichts.\n- F2.1: Wer erfasst?'
        _, questions, assumptions = read('RE-Analyse', self.ASKED, (RE, 'AN-01, AN-02 bestätigt'), (BOT, change))
        self.assertEqual((questions['F2.1'], assumptions), (True, {'AN-01': 'bestätigt', 'AN-02': 'bestätigt'}))
        self.assertEqual(read('RE-Analyse', (BOT, 'F1.1: Gilt AN-07 auch hier?'))[2], {'AN-07': 'offen'})
        self.assertEqual(read('RE-Analyse', (BOT, 'F1.1: Woran?\nWie AN-07: je Jahr.'), (RE, 'AN-07: bestätigt'))[2], {'AN-07': 'bestätigt'})

    def test_a_new_question_replaces_an_older_one(self):
        questions = read('RE-Analyse', (BOT, 'F1.1: Woran?'), (BOT, 'F2.1: (Punkt 2, ersetzt F1.1) Womit?'))[1]
        self.assertEqual(questions, {'F1.1': False, 'F2.1': True})

    def test_an_assumption_starts_with_its_criterion(self):
        result = read('RE-Analyse', (BOT, 'F1.1: Wer?\nAN-12-01: AK-12-03-01: Der Passus „A“ wird ersetzt durch „B“.'))[0]
        self.assertEqual(result['assumptions'][0]['text'], 'AK-12-03-01: Der Passus „A“ wird ersetzt durch „B“.')

    def test_approval_closes_the_concept_but_not_new_design_assumptions(self):
        result, questions, assumptions = read('RE-Design', self.ASKED, (BOT, '**Annahmen**\n- AN-03: Datum mit Tag.'))
        self.assertEqual(questions, {'F1.1': False})
        self.assertEqual(assumptions, {'AN-01': 'mit Freigabe übernommen', 'AN-02': 'mit Freigabe übernommen', 'AN-03': 'offen'})
        self.assertEqual(result['open'], 1)

    def test_draft_confirms_what_was_answered_in_free_words(self):
        draft = 'DATEN (bestätigt, AN-01)\nROLLE (nicht bestätigt, AN-02)'
        _, _, assumptions = read('RE-Analyse', self.ASKED, (RE, 'F1.1: AN-01: gern'), draft=draft)
        self.assertEqual(assumptions, {'AN-01': 'bestätigt', 'AN-02': 'offen'})

    def test_body_is_split_into_request_and_draft(self):
        body = 'Anliegen\n\n=== RE-Entwurf (Factory) ===\nZIEL\n=== Ende RE-Entwurf ===\nNachsatz'
        self.assertEqual(split_body(body), ('Anliegen\n\n\nNachsatz', 'ZIEL'))
        self.assertEqual(split_body('Nur Anliegen'), ('Nur Anliegen', ''))


class FakeGitHub:
    def __init__(self, account_type='User'):
        self.account_type = account_type
        self.comments = [self.comment(1, 9, 're-analyst', 'F1.1: Woran?\nAN-01: An der Nummer.')]
        self.requests = []
        self.labels = ['RE-Analyse', 'Kunde']
        self.changes = 0

    @staticmethod
    def comment(number, user, login, body):
        return {'id': number, 'user': {'id': user, 'login': login, 'type': 'User'}, 'body': body,
                'created_at': f'2026-12-18T09:{number:02d}:00Z'}

    def issue(self, number=12, labels=None, **more):
        labels = self.labels if labels is None else labels
        return {'number': number, 'title': 'Retouren', 'body': 'Anliegen', 'state': 'open', 'html_url': f'{REPO}/issues/{number}',
                'updated_at': str(len(self.comments) + self.changes), 'labels': [{'name': n} for n in labels], **more}

    def __call__(self, method, endpoint, payload=None):
        self.requests.append((method, endpoint))
        if endpoint == 'user':
            return {'id': 3, 'login': 'erika', 'type': self.account_type}
        if endpoint == 'repos/acme/webshop':
            return {'full_name': 'acme/webshop', 'default_branch': 'main'}
        if endpoint.startswith('repos/acme/webshop/issues?'):
            return [self.issue(), self.issue(13, labels=()), self.issue(14, pull_request={'url': 'x'})]
        if endpoint == 'repos/acme/webshop/issues/12':
            return self.issue()
        if endpoint == 'repos/acme/webshop/issues/13':
            return self.issue(13, labels=())
        if endpoint.startswith('repos/acme/webshop/issues/13/comments'):
            return []
        if endpoint.startswith('repos/acme/webshop/issues/12/labels'):
            self.changes += 1
            if method == 'POST':
                self.labels = self.labels + payload['labels']
            else:
                self.labels = [n for n in self.labels if n != endpoint.rsplit('/', 1)[1]]
            return []
        if endpoint.startswith('repos/acme/webshop/issues/12/comments'):
            if method == 'POST':
                self.comments.append(self.comment(len(self.comments) + 1, 3, 'erika', payload['body']))
                return self.comments[-1]
            return self.comments
        raise AssertionError(endpoint)


class ProjectCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        (self.root / config.CONFIG_NAME).write_text(config.build(REPO).to_json())
        self.github = FakeGitHub()
        self.workspace = Workspace(self.root, self.github)


class NoteTests(unittest.TestCase):
    def test_a_quotation_is_no_answer(self):
        note = 'Anmerkung zu Konzept, AN-01:\n> „F1.1: AN-01: bestätigt“\n\nDas stimmt so nicht.'
        _, questions, assumptions = read('RE-Analyse', (BOT, 'F1.1: Woran?\nAN-01: An der Nummer.'), (RE, note))
        self.assertEqual((questions, assumptions), ({'F1.1': True}, {'AN-01': 'offen'}))


class WorkspaceTests(ProjectCase):
    def test_token_is_checked_stored_privately_and_ignored_by_git(self):
        self.assertFalse(self.workspace.overview()['connected'])
        self.workspace.save_token(' github_pat_person \n')
        secret = self.root / '.env.re'
        self.assertEqual(secret.read_text(), 'GITHUB_RE_TOKEN=github_pat_person\n')
        self.assertEqual(secret.stat().st_mode & 0o777, 0o600)
        status = subprocess.run(['git', '-C', str(self.root), 'status', '--short'], capture_output=True, text=True).stdout
        self.assertNotIn('.env.re', status)
        self.assertTrue(Workspace(self.root, self.github).overview()['connected'])

    def test_an_expired_token_leads_back_to_the_setup(self):
        self.workspace.save_token('github_pat_person')

        def expired(*args):
            raise TokenRejected('HTTP 401')
        self.workspace.source.call = expired
        for workspace in (self.workspace, Workspace(self.root, expired)):  # while running, and at the start
            overview = workspace.overview()
            self.assertEqual((overview['connected'], overview['token_rejected']), (False, True))
        self.workspace.save_token('github_pat_new')
        self.assertTrue(self.workspace.overview()['connected'])

    def test_bot_access_is_refused(self):
        (self.root / '.gitignore').write_text('.env.analyst\n')
        (self.root / '.env.analyst').write_text('GITHUB_ANALYST_TOKEN=github_pat_bot\n')
        (self.root / '.env.analyst').chmod(0o600)
        with self.assertRaisesRegex(AccessError, 'Token des Bots'):
            self.workspace.save_token('github_pat_bot')
        self.github.account_type = 'Bot'
        with self.assertRaisesRegex(AccessError, 'persönlichen'):
            self.workspace.save_token('github_pat_other')
        self.assertFalse((self.root / '.env.re').exists())

    def test_only_features_with_a_phase_and_no_needless_reads(self):
        self.workspace.save_token('github_pat_person')
        first = self.workspace.overview()
        self.assertEqual([(f['ref'], f['open']) for f in first['features']], [(12, 1)])
        self.github.requests.clear()
        self.workspace.overview()
        self.assertEqual(len(self.github.requests), 1)

    def test_answer_is_written_once_and_never_past_an_unseen_contribution(self):
        self.workspace.save_token('github_pat_person')
        self.github.comments.append(FakeGitHub.comment(2, 9, 're-analyst', 'F1.2: Noch etwas?'))
        with self.assertRaisesRegex(AccessError, 'neuen Beitrag'):
            self.workspace.answer(12, 'F1.1: ja', '1')
        self.assertEqual(len(self.github.comments), 2)
        self.assertEqual(self.workspace.answer(12, 'F1.1: ja\n- AN-01: bestätigt', '2'), {'question_ids': ['F1.1']})
        feature = self.workspace.feature(12)
        self.assertEqual([q['open'] for q in feature['questions']], [False, True])
        self.assertEqual(feature['assumptions'][0]['status'], 'bestätigt')


class PbiCase(ProjectCase):
    """The PBIs come from the designer's branch, after acceptance from the default branch."""
    FOLDER = 'pbis/feature-12'

    def setUp(self):
        super().setUp()
        self.workspace.save_token('github_pat_person')
        self.origin = self.root / 'origin'
        self.git('init', '-q', '-b', 'main', str(self.origin), at=self.root)
        self.git('remote', 'add', 'origin', str(self.origin), at=self.root)
        self.commit('README.md', '# Webshop')

    def git(self, *args, at=None):
        subprocess.run(['git', '-C', str(at or self.origin), '-c', 'user.name=t', '-c', 'user.email=t@example.test', *args],
                       check=True, capture_output=True)

    def commit(self, name, text):
        path = self.origin / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        self.git('add', '-A')
        self.git('commit', '-qm', name)

    def read(self, phase='RE-Design'):
        self.github.labels = [phase]
        self.github.changes += 1
        self.workspace.pbi_reader.fetched_at = None
        return self.workspace.pbis(12)


class PbiTests(PbiCase):
    def test_nothing_there_yet(self):
        self.assertEqual(self.read(), {'files': [], 'commit': None, 'outdated': False, 'usage': ''})

    def test_design_branch_before_acceptance_and_default_branch_after(self):
        self.commit(f'{self.FOLDER}/PBI-12-01-annehmen.md', '# PBI-12-01 Alt')
        self.git('checkout', '-qb', 'claude/re-design-12-1')
        self.commit(f'{self.FOLDER}/PBI-12-01-annehmen.md', '# PBI-12-01 Retoure annehmen\n\n**AK-12-01-01 Frist**\nBinnen 14 Tagen.')
        self.commit(f'{self.FOLDER}/annahmen.md', 'Ohne Titel')
        self.git('checkout', '-qb', 'claude/re-design-123-1')
        self.commit(f'{self.FOLDER}/PBI-12-09-fremd.md', '# Anderes Feature')
        draft = self.read()
        self.assertEqual([(f['name'], f['title']) for f in draft['files']],
                         [('PBI-12-01-annehmen.md', 'PBI-12-01 Retoure annehmen'), ('annahmen.md', 'annahmen')])
        self.assertEqual(draft['files'][0]['text'], '**AK-12-01-01 Frist**\nBinnen 14 Tagen.')
        self.assertEqual((draft['branch'], draft['accepted'], draft['outdated']), ('claude/re-design-12-1', False, False))
        accepted = self.read('RE-Ausarbeitung-bestaetigt')
        self.assertEqual((accepted['branch'], accepted['accepted'], accepted['files'][0]['title']), ('main', True, 'PBI-12-01 Alt'))

    def test_ui_draft_from_its_branch_while_the_designer_works(self):
        folder = 'ui-design/entwuerfe/feature-12'
        self.commit(f'{folder}/ablauf.html', 'angenommen')
        self.git('checkout', '-qb', 'claude/re-ui-12-1')
        self.commit(f'{folder}/ablauf.html', 'neuer Ablauf')
        self.commit(f'{folder}/README.md', 'Übersicht')
        self.read('RE-UI-Design')
        draft = self.workspace.ui(12)
        self.assertEqual(([f['title'] for f in draft['files']], draft['prototype'], draft['accepted']), (['Ablauf und Skizzen'], False, False))
        self.assertEqual(self.workspace.ui_page(12, draft['commit'], 'ablauf.html'), 'neuer Ablauf')
        self.commit(f'{folder}/prototyp.html', 'klickbar')
        self.read('RE-UI-Design')
        self.assertEqual([f['name'] for f in self.workspace.ui(12)['files']], ['prototyp.html', 'ablauf.html'])
        self.assertTrue(self.workspace.ui(12)['prototype'])
        self.read('RE-Ausarbeitung-bestaetigt')
        self.assertEqual((self.workspace.ui(12)['accepted'], self.workspace.ui(12)['prototype']), (True, False))
        self.assertEqual(self.workspace.ui(13)['files'], [])

    def test_last_known_state_when_the_remote_is_unreachable(self):
        self.commit(f'{self.FOLDER}/PBI-12-01-annehmen.md', '# PBI-12-01 Retoure annehmen')
        self.read()
        self.origin.rename(self.root / 'gone')
        again = self.read()
        self.assertEqual((len(again['files']), again['outdated']), (1, True))

    def test_every_form_that_defines_an_id(self):
        text = ('# PBI-12-01 Retoure annehmen\n\n- Stand: heute\n\n## Ergebnis und Nutzen\nDas Lager nimmt sie an (R-07).\n\n'
                '## Akzeptanzkriterien\n* Sie hat eine Kennung. (AK-12-01-01)\n    * Sie ist eindeutig.\n* Sie hat eine Frist. (AK-12-01-02)\n\n'
                '| ID | Regel | Stand |\n| --- | --- | --- |\n| **R-07** | Zeichen `\\|` erlaubt | |\n| zu R-08 | nur erwähnt | |\n')
        self.assertEqual(entries_of(text), {
            'PBI-12-01': '**Retoure annehmen**\n\nDas Lager nimmt sie an (R-07).',
            'AK-12-01-01': 'Sie hat eine Kennung.\n    * Sie ist eindeutig.', 'AK-12-01-02': 'Sie hat eine Frist.',
            'R-07': '**Regel:** Zeichen `|` erlaubt'})

    def test_ids_are_found_in_models_and_other_features(self):
        table = '| ID | Inhalt |\n| --- | --- |\n'
        self.commit('domain-model.md', table + '| R-07 | 14 Tage |')
        self.commit(f'{self.FOLDER}/abhaengigkeiten.md', table + '| DEP-01 | alt |')
        self.git('checkout', '-qb', 'claude/re-design-12-1')
        self.commit(f'{self.FOLDER}/abhaengigkeiten.md', table + '| DEP-01 | neu |')
        self.git('checkout', '-qb', 'claude/re-design-7-1', 'main')
        self.commit('pbis/feature-7/abhaengigkeiten.md', table + '| DEP-02 | aus #7 |')
        self.read()
        found = self.workspace.entries(12)
        self.assertEqual({name: (e['text'], e['ref']) for name, e in found.items()},
                         {'R-07': ('**Inhalt:** 14 Tage', None), 'DEP-01': ('**Inhalt:** neu', 12), 'DEP-02': ('**Inhalt:** aus #7', 7)})
        self.read('RE-Ausarbeitung-bestaetigt')
        self.assertEqual(self.workspace.entries(12)['DEP-01']['text'], '**Inhalt:** alt')


# Stands in for Claude Code: answers with its arguments and what it finds in the folder.
FAKE_ENGINE = """
import json, os, sys, time
question = sys.stdin.read()
say = lambda **event: print(json.dumps(event), flush=True)
say(type='system', subtype='init', session_id='s-1')
say(type='stream_event', event={'type': 'message_start'})
say(type='stream_event', event={'type': 'content_block_delta', 'delta': {'type': 'text_delta', 'text': 'Moment'}})
if 'langsam' in question: time.sleep(30)
if 'stumm' in question: sys.exit('kaputt')
files = sorted(os.path.relpath(os.path.join(d, f)) for d, _, names in os.walk('.') for f in names)
answer = {'session': sys.argv[1], 'question': question, 'files': files,
          'token': os.environ.get('GITHUB_ANALYST_TOKEN')}
say(type='result', subtype='success', is_error='fehler' in question, session_id='s-1', result=json.dumps(answer))
"""


class ChatTests(PbiCase):
    def setUp(self):
        super().setUp()
        self.commit('domain-model.md', 'Retoure')
        self.git('checkout', '-qb', 'codex/re-feature-12-1')
        self.commit('domain-model.md', 'Retoure mit Frist')
        self.git('checkout', '-qb', 'codex/re-design-12-1', 'main')
        self.commit(f'{self.FOLDER}/PBI-12-01-annehmen.md', '# PBI-12-01 Retoure annehmen')
        self.chat = Chat(self.workspace, lambda engine, session: [sys.executable, '-c', FAKE_ENGINE, session or '-'])
        self.addCleanup(self.chat.close)

    def wait(self, until=lambda state: not state['busy']):
        for _ in range(400):
            state = self.chat.state()
            if until(state):
                return state
            time.sleep(0.02)
        self.fail(state)

    def ask(self, text):
        self.chat.ask(text)
        return self.wait()

    def test_answers_from_the_texts_and_continues_the_conversation(self):
        with patch.dict(os.environ, GITHUB_ANALYST_TOKEN='geheim'):
            first = json.loads(self.ask('Passt das zusammen?')['messages'][-1]['text'])
        self.assertIsNone(first['token'])
        self.assertEqual(first['session'], '-')
        self.assertEqual(first['files'], ['UEBERSICHT.md', 'features/12/dialog.md', 'features/12/konzept.md',
                                          'features/12/modelle/domain-model.md', 'features/12/pbis/PBI-12-01-annehmen.md',
                                          'features/13/konzept.md', 'modelle/README.md', 'modelle/domain-model.md'])
        self.github.comments.append(FakeGitHub.comment(2, 3, 'erika', 'F1.1: ja'))
        second = json.loads(self.ask('Und jetzt?')['messages'][-1]['text'])
        self.assertEqual(second['session'], 's-1')
        self.assertEqual(second['question'], 'Seit deiner letzten Antwort geändert: features/12/dialog.md. '
                                             'Lies diese Dateien bei Bedarf neu.\n\nUnd jetzt?')

    def test_without_its_own_command_the_engine_of_the_project_answers(self):
        program = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'codex'
        program.write_text(f'#!{sys.executable}\nimport json, sys\nsys.stdin.read()\n'
                           "print(json.dumps({'type': 'item.completed', 'item': {'type': 'agent_message', 'text': ' '.join(sys.argv[1:])}}))\n"
                           "print(json.dumps({'type': 'turn.completed'}))\n", encoding='utf-8')
        program.chmod(0o755)
        self.chat = Chat(self.workspace)
        self.addCleanup(self.chat.close)
        with patch.dict(os.environ, PATH=f'{program.parent}{os.pathsep}{os.environ["PATH"]}'):
            state = self.ask('Passt das zusammen?')
        self.assertEqual(state['error'], '')
        self.assertIn('--sandbox read-only', state['messages'][-1]['text'])

    def test_failures_are_shown_and_the_next_question_works(self):
        self.assertIn('kaputt', self.ask('stumm')['error'])
        self.assertIn('Codex meldet: „', self.ask('fehler')['error'])
        self.assertEqual(self.ask('gut')['error'], '')
        self.chat.command = lambda engine, session: ['gibt-es-nicht-klaerung']
        self.assertIn('nicht installiert', self.ask('noch eine')['error'])

    def test_a_running_answer_can_be_stopped(self):
        self.chat.ask('langsam')
        self.wait(lambda state: state['partial'] == 'Moment')
        with self.assertRaisesRegex(AccessError, 'noch beantwortet'):
            self.chat.ask('zweite')
        self.chat.stop()
        state = self.chat.state()
        self.assertEqual((state['busy'], state['messages'][-1]), (False, {'role': 'assistant', 'text': 'Moment', 'stopped': True}))
        self.chat.reset()
        self.assertEqual(self.chat.state()['messages'], [])

    def test_every_file_says_whether_it_is_a_draft(self):
        files = snapshot_files(self.workspace.knowledge())
        self.assertIn('Stand: Entwurf des Requirements Designers', files['features/12/pbis/PBI-12-01-annehmen.md'])
        self.assertIn('Stand: angenommen', files['modelle/domain-model.md'])
        self.assertIn('Stand: Entwurf des Analysten zu #12', files['features/12/modelle/domain-model.md'])

    def test_codex_events(self):
        answer = Answer()
        for event in ({'type': 'thread.started', 'thread_id': 't-1'}, {'type': 'turn.started'},
                      {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'Ja.'}}, {'type': 'turn.completed'}):
            answer.read(json.dumps(event))
        self.assertEqual((answer.session, answer.text, answer.done, answer.failure), ('t-1', 'Ja.', True, None))


class PhaseTests(ProjectCase):
    def setUp(self):
        super().setUp()
        self.workspace.save_token('github_pat_person')
        self.github.comments.append(FakeGitHub.comment(2, 3, 'erika', 'F1.1: ja\nAN-01: bestätigt'))

    def test_only_the_next_step_of_the_re_is_allowed(self):
        allowed = {(None, 'RE-Eingang'), ('RE-Analyse', 'RE-Umfang-bestaetigt'),
                   ('RE-Umfang-zur-Sichtung', 'RE-Umfang-bestaetigt'), ('RE-Design', 'RE-Ausarbeitung-bestaetigt'),
                   ('RE-UI-Design', 'RE-Ausarbeitung-bestaetigt')}
        for current in (None, *PHASES):
            for target in (None, *PHASES):
                labels = ['Kunde'] + ([current] if current else [])
                with self.subTest(current=current, target=target):
                    if (current, target) in allowed:
                        self.assertEqual(checked_step(labels, target), target)
                    else:
                        with self.assertRaises(AccessError):
                            checked_step(labels, target)
        with self.assertRaisesRegex(AccessError, 'mehrere'):
            checked_step(['RE-Analyse', 'RE-Design'], 'RE-Umfang-bestaetigt')

    def test_label_replaces_the_old_phase_and_keeps_other_labels(self):
        feature = self.workspace.feature(12)
        self.assertEqual(feature['next_phase'], 'RE-Umfang-bestaetigt')
        self.workspace.set_phase(12, feature['next_phase'], feature['version'])
        self.assertEqual(self.github.labels, ['Kunde', 'RE-Umfang-bestaetigt'])
        self.assertIsNone(self.workspace.feature(12)['next_phase'])

    def test_a_state_the_re_has_not_seen_is_not_approved(self):
        version = self.workspace.feature(12)['version']
        self.github.comments.append(FakeGitHub.comment(3, 9, 're-analyst', 'F1.2: Noch etwas?'))
        with self.assertRaisesRegex(AccessError, 'nicht gesetzt'):
            self.workspace.set_phase(12, 'RE-Umfang-bestaetigt', version)
        self.assertEqual(self.github.labels, ['RE-Analyse', 'Kunde'])

    def test_nothing_open_is_approved_silently(self):
        self.github.comments.append(FakeGitHub.comment(3, 9, 're-analyst', 'F2.1: Noch etwas:\nAN-02: Nur im Inland.'))
        with self.assertRaisesRegex(AccessError, 'noch Fragen oder Annahmen offen'):
            self.workspace.set_phase(12, 'RE-Umfang-bestaetigt', self.workspace.feature(12)['version'])
        self.assertEqual(self.github.labels, ['RE-Analyse', 'Kunde'])

    def test_issues_without_any_phase_can_be_started(self):
        self.assertEqual([i['ref'] for i in self.workspace.overview()['startable']], [13])
        self.github.labels = ['RE-Analyse', 'RE-Design']
        self.assertEqual([i['ref'] for i in self.workspace.overview()['startable']], [13])
        self.github.labels = []
        overview = self.workspace.overview()
        self.assertEqual([i['ref'] for i in overview['startable']], [12, 13])
        self.workspace.set_phase(12, 'RE-Eingang', overview['startable'][0]['version'])
        self.assertEqual(self.github.labels, ['RE-Eingang'])


class PersonalGitLabTests(unittest.TestCase):
    URL = 'https://gitlab.example.test/gruppe/shop'

    def connect(self, user, **kwargs):
        def transport(method, endpoint, payload=None):
            return user if endpoint == 'user' else {'id': 7, 'path_with_namespace': 'gruppe/shop', 'web_url': self.URL}
        return gitlab.GitLabConnector(self.URL, 'token', transport, **kwargs)

    def test_person_only_where_a_person_is_expected(self):
        person, bot = {'id': 3, 'username': 'erika'}, {'id': 9, 'username': 'project_7_bot_x', 'bot': True}
        self.assertEqual(self.connect(person, personal=True).user, person)
        self.assertEqual(self.connect(bot).user, bot)
        for user, kwargs in ((person, {}), (bot, {'personal': True})):
            with self.assertRaises(AccessError):
                self.connect(user, **kwargs)

    def test_linear_is_refused_clearly(self):
        cfg = config.build('https://linear.app/acme/team/WEB', repository=REPO)
        with self.assertRaisesRegex(AccessError, 'linear noch nicht'):
            registry.connect_person(cfg, 'token')


class ServerTests(ProjectCase):
    def setUp(self):
        super().setUp()
        self.workspace.save_token('github_pat_person')
        self.server = create_server(self.workspace, 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, path, data=None, **headers):
        body = json.dumps(data).encode() if data is not None else None
        request = Request(f'http://127.0.0.1:{self.server.server_port}{path}', body, headers)
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, response.read().decode()
        except HTTPError as error:
            with error:
                return error.code, error.read().decode()

    def test_page_and_every_file_it_needs(self):
        for path in ('/', '/app.js', '/answer.js', '/text.js', '/notes.js', '/chat.js', '/phases.js', '/open.js', '/ui-draft.js', '/style.css'):
            self.assertEqual(self.request(path)[0], 200, path)
        self.assertEqual(self.request('/../server.py')[0], 404)

    def test_chat(self):
        json_type = {'Content-Type': 'application/json'}
        self.server.RequestHandlerClass.chat.command = lambda engine, session: ['gibt-es-nicht-klaerung']
        self.assertEqual(json.loads(self.request('/api/chat')[1])['messages'], [])
        self.assertEqual(self.request('/api/chat', {'text': ' '}, **json_type)[0], 502)
        self.assertEqual(self.request('/api/chat', {'text': 'Frage'}, **json_type)[0], 200)
        self.assertEqual(json.loads(self.request('/api/chat/stop', {}, **json_type)[1])['busy'], False)
        self.assertEqual(json.loads(self.request('/api/chat/reset', {}, **json_type)[1])['messages'], [])
        self.server.RequestHandlerClass.chat.close()

    def test_answer_and_conflict(self):
        answer = {'text': 'F1.1: ja', 'last_seen': '1'}
        json_type = {'Content-Type': 'application/json'}
        self.assertEqual(self.request('/api/features/12/answer', answer, **json_type)[0], 200)
        self.assertEqual(self.request('/api/features/12/answer', answer, **json_type)[0], 409)
        self.assertEqual(self.request('/api/features/12/answer', {'text': 'x'}, **json_type)[0], 400)

    def test_a_ui_draft_runs_in_a_sandbox_of_its_own(self):
        commit = 'a' * 40
        with patch.object(self.workspace, 'ui_page', return_value='<h1>Entwurf</h1>') as page:
            with urlopen(f'http://127.0.0.1:{self.server.server_port}/ui/12/{commit}/prototyp.html', timeout=5) as response:
                policy, text = response.headers['Content-Security-Policy'], response.read().decode()
            page.assert_called_once_with(12, commit, 'prototyp.html')
            for path in (f'/ui/12/{commit}/../x.html', '/ui/12/main/prototyp.html', f'/ui/12/{commit}/README.md'):
                self.assertEqual(self.request(path)[0], 404, path)
        self.assertIn('Entwurf', text)
        self.assertIn('data-ui', text)  # the script for notes
        self.assertTrue(policy.startswith("sandbox allow-scripts; default-src 'none'"))
        self.assertNotIn('allow-same-origin', policy)

    def test_other_websites_cannot_use_the_server(self):
        answer = {'text': 'F1.1: ja', 'last_seen': '1'}
        self.assertEqual(self.request('/api/features/12/answer', answer, **{'Content-Type': 'text/plain'})[0], 415)
        self.assertEqual(self.request('/api/overview', Host='evil.example:80')[0], 403)
        self.assertEqual(len(self.github.comments), 1)


@unittest.skipUnless(shutil.which('node'), 'Node ist nur für diesen Test nötig, nicht für die UI')
class AnswerTextTests(unittest.TestCase):
    def test_answer_and_notes(self):
        # Without a package.json older Node versions read .js as CommonJS; a copy as .mjs works everywhere.
        module = lambda text: re.sub(r"'[./a-z]*/([\w-]+)\.js'", r"'./\1.mjs'", text)
        for name in ('answer', 'notes', 'chat', 'open', 'ui_draft'):
            with self.subTest(name), tempfile.TemporaryDirectory() as folder:
                for script in (ROOT / 'scripts/klaerung/ui').glob('*.js'):
                    Path(folder, f'{script.stem}.mjs').write_text(module(script.read_text()))
                Path(folder, f'{name}.test.mjs').write_text(module((ROOT / f'tests/klaerung_{name}.test.mjs').read_text()))
                result = subprocess.run(['node', '--test', str(Path(folder, f'{name}.test.mjs'))], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()

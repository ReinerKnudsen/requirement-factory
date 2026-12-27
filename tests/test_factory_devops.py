"""The exchange with Azure DevOps: cleaning, the exported fields, the page and the feature intake."""
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / '.agents/skills/use-analyst/scripts'), str(ROOT / 'scripts')]
import factory_devops  # noqa: E402
from devops.export import Export  # noqa: E402
from devops.intake import take_over  # noqa: E402
from devops.page import render, to_html  # noqa: E402
from devops.wording import spans  # noqa: E402
from factory_source.base import Connector  # noqa: E402
from factory_source.common import AccessError  # noqa: E402
from factory_source.github import GitHubConnector  # noqa: E402
from factory_source.gitlab import GitLabConnector  # noqa: E402

URL = 'https://git.example.test/shop/retouren'
ACCEPT = '''## Ergebnis und Nutzen

Das Lager nimmt eine Retoure an.

## Akzeptanzkriterien

* Eine Retoure hat eine Kennung. (AK-12-01-01)
    * Sie beginnt mit `R-`.
* Das Lager bestätigt den Eingang. (AK-12-01-04)
* Fehlt der Beleg, (AK-12-01-02)
    * gelten die Regeln aus PBI-12-02.
* Der Kunde wird benachrichtigt. (AK-12-01-03)

## Testfälle

Entworfen, nicht ausgeführt. Kennungen wie in [PBI-12-02](PBI-12-02-ablehnen.md).

| TF | AK | Ausgangslage, Eingabe, Handlung | Sollergebnis |
| --- | --- | --- | --- |
| TF-12-01-01 | AK-12-01-01, -04 | Kennung `R-01  ` | Angenommen |
| TF-12-01-03 | AK-12-01-01 bis -03 | Wie TF-12-01-01, ohne Beleg | Wie in AK-12-02-01 |

## Vorleistungen und Abhängigkeiten

- Benötigt: DEP-1.

## Umfang und Ausschlüsse

Ausgeschlossen: Lagerort ([#15](https://git.example.test/shop/retouren/-/issues/15), PBI-12-02), Fristen (AN-12-01, bestätigt; #15), Rabatt (AN-3)%s.

## Fachliche Grundlagen

R-7, AN-12-01, Beitrag 4711.
'''
REJECT = '''## Ergebnis und Nutzen

Das Lager lehnt ab.

## Akzeptanzkriterien

* Der Grund wird genannt. (AK-12-02-01)

## Testfälle

| TF | AK | Handlung | Sollergebnis |
| --- | --- | --- | --- |
| TF-12-02-01 | AK-12-02-01 | Ablehnen | Grund sichtbar |
'''
NEEDS = '''| Beziehung | Vorläufer → Nachfolger | Benötigte Vorleistung | Art | Zeitpunkt |
| --- | --- | --- | --- | --- |
| DEP-1 | [#15 Lagerort](https://git.example.test/shop/retouren/-/issues/15) → PBI-12-01 | Ein Lagerort (AK-15-01-01) | Daten | Abnahme |
| DEP-2 | PBI-12-01 → PBI-12-02 | Eine Retoure | Daten | Abnahme |
| DEP-3 | #15 → [PBI-12-01](PBI-12-01-annehmen.md), [-02](PBI-12-02-ablehnen.md) | Wie DEP-1 | Daten | Abnahme |
'''


class Source(Connector):
    name = 'fake'

    def __init__(self, label='RE-Ausarbeitung-bestaetigt'):
        self.label, self.created = label, []

    def show(self, iid):
        return {'iid': iid, 'title': {12: 'Retoure annehmen', 15: 'Lagerort pflegen'}[iid], 'description': '',
                'state': 'opened', 'labels': [self.label], 'updated_at': 'v1'}

    def issue_url(self, iid):
        return f'{URL}/-/issues/{iid}'

    def open_issues(self):
        return [{'iid': 3, 'description': 'Text\n\nQuelle: Azure DevOps, Feature 4711\n'}]

    def create_issue(self, title, body):
        self.created.append((title, body))
        return {'iid': 4}


class Reader:
    def __init__(self, extra='', accepted=True, outdated=False):
        self.files = [{'name': 'PBI-12-01-annehmen.md', 'title': 'PBI-12-01 Retoure annehmen', 'text': ACCEPT % extra},
                      {'name': 'PBI-12-02-ablehnen.md', 'title': 'PBI-12-02 Retoure ablehnen', 'text': REJECT},
                      {'name': 'pbi-abhaengigkeiten.md', 'title': 'Abhängigkeiten', 'text': NEEDS}]
        self.state = {'commit': 'abcdef1234', 'accepted': accepted, 'outdated': outdated}

    def read(self, ref, phase):
        return {'files': self.files if ref == 12 else [], **self.state}


def export(reader=None, source=None):
    return Export(source or Source(), reader or Reader(), URL).feature(12)


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.first, self.second = export()[2]

    def test_criteria_are_numbered_without_ids(self):
        self.assertEqual(self.first.criteria, '1. Eine Retoure hat eine Kennung.\n    * Sie beginnt mit `R-`.\n'
                         '2. Das Lager bestätigt den Eingang.\n3. Fehlt der Beleg,\n'
                         '    * gelten die Regeln aus PBI „Retoure ablehnen“.\n4. Der Kunde wird benachrichtigt.')

    def test_test_cases_name_the_numbers_of_the_criteria(self):
        rows = self.first.tests.splitlines()
        self.assertEqual(rows[0], 'Entworfen, nicht ausgeführt. Kennungen wie in PBI „Retoure ablehnen“.')
        self.assertEqual(rows[2], '| Nr. | Kriterium | Ausgangslage, Eingabe, Handlung | Sollergebnis |')
        self.assertEqual(rows[4], '| 1 | 1, 2 | Kennung `R-01  ` | Angenommen |')
        # -01 to -03 are the places 1, 3 and 4, because -04 was inserted as the second criterion
        self.assertEqual(rows[5], '| 2 | 1, 3 bis 4 | Wie Testfall 1, ohne Beleg | Wie in Kriterium 1 aus PBI „Retoure ablehnen“ |')

    def test_description_keeps_scope_and_what_must_exist_first(self):
        self.assertEqual(self.first.title, 'Retoure annehmen')
        self.assertIn('Ausgeschlossen: Lagerort (Feature „Lagerort pflegen“, PBI „Retoure ablehnen“), '
                      'Fristen (Feature „Lagerort pflegen“), Rabatt.', self.first.description)
        self.assertTrue(self.first.description.endswith(
            '### Setzt voraus\n\n- Feature „Lagerort pflegen“: Ein Lagerort\n- Feature „Lagerort pflegen“: Ein Lagerort'))
        self.assertTrue(self.second.description.endswith(
            '- PBI „Retoure annehmen“: Eine Retoure\n- Feature „Lagerort pflegen“: Ein Lagerort'))
        self.assertNotIn('4711', self.first.description)

    def test_refuses_the_feature_while_an_internal_id_is_left(self):
        with self.assertRaises(AccessError) as raised:
            export(Reader(', Regel R-7 und [Kommentar](https://git.example.test/shop/retouren/-/issues/12#note_9)'))
        self.assertIn('PBI-12-01: R-7 in', str(raised.exception))
        self.assertIn('Verweis auf einen Kommentar', str(raised.exception))

    def test_refuses_unknown_ids(self):
        for extra in (', AK-12-01-09', ', PBI-12-07', ', TF-12-01-01 bis -07'):
            with self.assertRaises(AccessError, msg=extra):
                export(Reader(extra))

    def test_only_accepted_and_current_features(self):
        for reader, source in ((Reader(), Source('RE-Design')), (Reader(accepted=False), None), (Reader(outdated=True), None)):
            with self.assertRaises(AccessError):
                export(reader, source)

    def test_spans(self):
        self.assertEqual(spans([1, 2, 3, 5]), '1 bis 3, 5')


class PageTests(unittest.TestCase):
    def test_page_shows_text_and_keeps_markup_out(self):
        title, commit, items = export()
        page = render(title + ' <script>', commit, items)
        self.assertEqual(page.count('Kopieren</button>'), 8)
        self.assertIn('Retoure annehmen &lt;script&gt;', page)
        self.assertEqual(page.count('<script>'), 1)
        self.assertNotRegex(page, r'\b(?:AK|TF|PBI|AN|DEP)-\d')

    def test_nested_lists_tables_and_spaces_in_test_values(self):
        self.assertEqual(to_html('1. Eins\n    * a\n    * b\n2. Zwei'),
                         '<ol><li>Eins<ul><li>a</li><li>b</li></ul></li><li>Zwei</li></ol>')
        table = to_html('| A | B |\n| --- | --- |\n| `x\\|y` | ` 1  2` |')
        self.assertEqual(table.count('<tr>'), 2)
        self.assertIn('<code>x|y</code>', table)
        self.assertIn('<code>\u00a01\u00a0\u00a02</code>', table)


class IntakeTests(unittest.TestCase):
    def test_creates_the_issue_with_its_origin(self):
        source = Source()
        take_over(source, 47, ' Fahrzeug\nerfassen ', 'Als Verwaltung …\n')
        self.assertEqual(source.created, [('Fahrzeug erfassen', 'Als Verwaltung …\n\nQuelle: Azure DevOps, Feature 47\n')])

    def test_refuses_duplicates_commands_and_empty_text(self):
        source = Source()
        for number, text in ((4711, 'Text'), (5, 'Text\n/label ~RE-Eingang'), (5, ' '), (5, '=== RE-Entwurf (Factory) ===')):
            with self.assertRaises(AccessError):
                take_over(source, number, 'Titel', text)
        self.assertEqual(source.created, [])

    def test_connectors_assign_the_issue_to_the_person(self):
        calls = []

        def call(*args):
            calls.append(args)
            return {'number': 4, 'iid': 4}

        for connector, prefix in ((GitLabConnector, 'projects/7/'), (GitHubConnector, 'repos/acme/shop/')):
            source = connector.__new__(connector)
            source.call, source.prefix, source.token, source.user = call, prefix, 'secret', {'id': 3, 'login': 'erika'}
            self.assertEqual(source.create_issue('Titel', 'Text')['iid'], 4)
            with self.assertRaises(AccessError):
                source.create_issue('Titel', 'mit secret')
        self.assertEqual(calls, [
            ('POST', 'projects/7/issues', {'title': 'Titel', 'description': 'Text', 'assignee_ids': [3]}),
            ('POST', 'repos/acme/shop/issues', {'title': 'Titel', 'body': 'Text', 'assignees': ['erika']})])


class CommandTests(unittest.TestCase):
    def test_the_page_stays_out_of_git(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            workspace = SimpleNamespace(root=root, connected=Source, pbi_reader=Reader(), config=SimpleNamespace(url=URL))
            for _ in range(2):
                path = factory_devops.export(workspace, 12)
            self.assertIn('Retoure annehmen', path.read_text(encoding='utf-8'))
            self.assertEqual(subprocess.check_output(['git', '-C', str(root), 'status', '--porcelain'], text=True), '')
            self.assertEqual((root / '.git/info/exclude').read_text().count('devops-fassung/'), 1)


if __name__ == '__main__':
    unittest.main()

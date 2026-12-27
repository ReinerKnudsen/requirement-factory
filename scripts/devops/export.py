"""Builds the Azure DevOps version of a feature's accepted PBIs."""
from __future__ import annotations

from dataclasses import dataclass
import re

from factory_source.common import ACCEPTED, AccessError
from klaerung.dialog import FINISHED_PHASES

from .wording import Wording

PBI_TITLE = re.compile(r'(PBI-(\d+)-(\d+))\s+(.+)')
CRITERION = re.compile(r'[*-] +(?P<text>.*?)\s*\((?P<id>AK-[\d-]+)\)\s*$')
TEST_ROW = re.compile(r'\|\s*(?P<id>TF-[\d-]+)\s*\|')
CELL = re.compile(r'(?<!\\)\|')


@dataclass(frozen=True)
class Item:
    """One PBI, field by field, as Markdown."""
    title: str
    description: str
    criteria: str
    tests: str


def sections(text):
    """{heading: text} of the second-level sections."""
    parts = re.split(r'^## +(.+?)\s*$', text, flags=re.M)
    return {title: body.strip() for title, body in zip(parts[1::2], parts[2::2])}


def cells(line):
    return [cell.strip() for cell in CELL.split(line.strip())[1:-1]]


class Names:
    """Titles and numbers behind the IDs, read from the PBIs in Git and from the feature issues."""

    def __init__(self, source, reader):
        self.source, self.reader = source, reader
        self.features, self.folders, self.places = {}, {}, {}

    def feature_title(self, number):
        if number not in self.features:
            self.features[number] = self.source.show(number).get('title') or f'Nr. {number} ohne Titel'
        return self.features[number]

    def folder(self, feature):
        """All files of the feature's PBI folder: {PBI ID or file name: (title, text)}."""
        if feature not in self.folders:
            files = self.reader.read(feature, ACCEPTED)['files']
            named = ((PBI_TITLE.match(f['title']), f) for f in files)
            self.folders[feature] = {m[1] if m else f['name']: (m[4] if m else f['title'], f['text']) for m, f in named}
        return self.folders[feature]

    def pbi(self, pbi):
        found = self.folder(int(pbi.split('-')[1])).get(pbi)
        if not found:
            raise AccessError(f'{pbi} wird erwähnt, ist aber nicht zu finden.')
        return found

    def pbi_title(self, pbi):
        return self.pbi(pbi)[0]

    def positions(self, kind, pbi):
        """{ID: number in Azure DevOps} of the criteria (AK) or test cases (TF): their place in the PBI."""
        if (kind, pbi) not in self.places:
            heading, form = {'AK': ('Akzeptanzkriterien', CRITERION), 'TF': ('Testfälle', TEST_ROW)}[kind]
            found = map(form.match, sections(self.pbi(pbi)[1]).get(heading, '').splitlines())
            self.places[kind, pbi] = {m['id']: n for n, m in enumerate(filter(None, found), 1)}
        return self.places[kind, pbi]


class Export:
    def __init__(self, source, reader, project_url):
        self.source, self.reader = source, reader
        self.names = Names(source, reader)
        self.wording = Wording(self.names, project_url)
        self.problems = []

    def feature(self, number):
        """(feature title, commit, items); refuses the whole feature while any internal ID is left."""
        feature = self.source.feature(number)
        if feature.phase not in FINISHED_PHASES:
            raise AccessError(f'„{feature.title}“ ist noch nicht angenommen (Phase: {feature.phase or "keine"}). '
                              f'Nach Azure DevOps gehen nur Features mit {ACCEPTED}.')
        found = self.reader.read(number, feature.phase)
        if found['files'] and not found['accepted']:
            raise AccessError('Die angenommenen PBIs sind noch nicht im Hauptbranch.')
        if found['outdated']:
            raise AccessError('Der aktuelle Stand lässt sich nicht aus Git holen; bitte die Verbindung prüfen.')
        self.names.features[number] = feature.title
        pbis = [name for name in self.names.folder(number) if name.startswith('PBI-')]
        if not pbis:
            raise AccessError(f'Zu „{feature.title}“ gibt es keine PBIs.')
        items = [self._item(pbi) for pbi in pbis]
        if self.problems:
            raise AccessError('Diese Stellen enthalten interne Angaben, die sich nicht ersetzen lassen:\n'
                              + '\n'.join(f'- {p}' for p in self.problems))
        return feature.title, found['commit'], items

    def _item(self, pbi):
        title, text = self.names.pbi(pbi)
        found = sections(text)
        for required in ('Ergebnis und Nutzen', 'Akzeptanzkriterien', 'Testfälle'):
            if not found.get(required):
                self.problems.append(f'{pbi}: Der Abschnitt „{required}“ fehlt oder ist leer.')
        description = [self._clean(pbi, found.get('Ergebnis und Nutzen', ''))]
        if found.get('Umfang und Ausschlüsse'):
            description.append('### Umfang\n\n' + self._clean(pbi, found['Umfang und Ausschlüsse']))
        needed = self._needed(pbi)
        if needed:
            description.append('### Setzt voraus\n\n' + '\n'.join(f'- {n}' for n in needed))
        return Item(self._clean(pbi, title), '\n\n'.join(description),
                    self._criteria(pbi, found.get('Akzeptanzkriterien', '')), self._tests(pbi, found.get('Testfälle', '')))

    def _clean(self, pbi, text):
        """Line by line, so that a problem names the line it is in."""
        lines = []
        for line in text.splitlines():
            cleaned, left = self.wording.clean(line, pbi)
            self.problems += [f'{pbi}: {i} in „{line.strip()[:100]}“' for i in left]
            lines.append(cleaned.rstrip())
        return '\n'.join(lines)

    def _criteria(self, pbi, text):
        """A numbered list, so that the test cases can say which criterion they check."""
        lines, number = [], 0
        for line in text.splitlines():
            match = CRITERION.match(line)
            if match:
                number += 1
                line = f'{number}. {match["text"]}'
            elif re.match(r'[*-] ', line):
                self.problems.append(f'{pbi}: Kriterium ohne AK-ID am Zeilenende: „{line.strip()[:100]}“')
            lines.append(line)
        return self._clean(pbi, '\n'.join(lines))

    def _tests(self, pbi, text):
        lines = []
        for line in text.splitlines():
            row = cells(line) if line.startswith('|') else []
            if row[:2] == ['TF', 'AK']:
                line = '| ' + ' | '.join(['Nr.', 'Kriterium', *row[2:]]) + ' |'
            elif TEST_ROW.match(line):
                number, checks, *rest = (self._clean(pbi, cell) for cell in row)
                line = '| ' + ' | '.join([number.removeprefix('Testfall '), checks.replace('Kriterium ', ''), *rest]) + ' |'
                lines.append(line)
                continue
            lines.append(self._clean(pbi, line))
        return '\n'.join(lines)

    def _needed(self, pbi):
        """What must exist first, from the dependency tables: "Vorläufer → Nachfolger | Benötigte Vorleistung"."""
        needed = []
        text = self.names.folder(int(pbi.split('-')[1])).get('pbi-abhaengigkeiten.md', ('', ''))[1]
        rows = [cells(line) for line in text.splitlines() if re.match(r'\|\s*DEP-', line)]
        # Shorter tables list what other features get from here.
        rows = {row[0]: row for row in rows if len(row) > 4 and '→' in row[1]}
        for row in rows.values():
            before, _, after = row[1].partition('→')
            same = re.fullmatch(r'Wie (DEP-\d+)', row[2])  # "the same as over there"
            required = rows[same[1]][2] if same and same[1] in rows else row[2]
            required = re.sub(r'\s*\((?:nur )?(?:AK|TF)-[^)]*\)', '', required)  # the title of the PBI is enough here
            successors = re.sub(r'(PBI-\d+)-\d+((?:\W+-\d{2}\b)+)', lambda m: m[0] + ' ' + ' '.join(
                f'{m[1]}{n}' for n in re.findall(r'-\d{2}\b', m[2])), re.sub(r'\]\([^)]*\)', ']', after))
            if re.search(rf'\b{pbi}\b', successors):
                needed.append(f'{self._clean(pbi, before.strip())}: {self._clean(pbi, required)}')
        return needed

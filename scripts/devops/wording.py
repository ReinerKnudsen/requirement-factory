"""Removes the Factory's internal IDs from a text, or says which ones it cannot remove.

Fixed rules, no AI: criteria and test cases become numbers, PBIs and features become titles,
references to assumptions, rules and decisions disappear together with their brackets.
Text in backticks is example data of the product and stays as it is.
"""
from __future__ import annotations

import re

from factory_source.common import AccessError

CODE = re.compile(r'`[^`\n]*`')
LINK = re.compile(r'\[([^\]\n]*)\]\(([^)\s]*)\)')
BRACKETS = re.compile(r'\s*\(([^()]*)\)')
# Nothing outside the Factory can look these up.
BACKGROUND = r'(?:AN|R|B|Q|DEC|ADR|DEP|LAUF)-\d+(?:-\d+)*|[FID]\d+\.\d+'
NEXT = r'(?:\s*(?:,|und|oder|bis|bzw\.)\s*-\d{2}\b)*'  # "AK-12-01-02, -03 und -05"
CRITERION = rf'(AK|TF)-(\d+-\d+)-(\d+)({NEXT})'
PBI = rf'PBI-(\d+)-(\d+)({NEXT})'
FEATURE = r'(?<![\w&])#(\d+)\b'
KNOWN = re.compile(rf'\b{CRITERION}|\b{PBI}|{FEATURE}')
LEFT = re.compile(rf'\b(?:{BACKGROUND})\b|\b(?:AK|TF|PBI)-\d+(?:-\d+)*|{FEATURE}|\bBeitrag \d{{4,}}|\ue000')
COMMENT = '\ue000'  # stands for a link to one comment in the source
WORDS = {'AK': 'Kriterium', 'TF': 'Testfall'}


def spans(numbers):
    """[1, 2, 3, 5] -> "1 bis 3, 5"."""
    groups = []
    for number in numbers:
        if groups and groups[-1][1] == number - 1:
            groups[-1][1] = number
        else:
            groups.append([number, number])
    return ', '.join(f'{a} bis {b}' if b > a else str(a) for a, b in groups)


class Wording:
    """`names` answers feature_title(number), pbi_title(id) and positions('AK' or 'TF', pbi id)."""

    def __init__(self, names, project_url):
        self.names, self.project_url = names, project_url.rstrip('/')

    def clean(self, text, pbi=None):
        """(text without internal IDs, IDs that are still in it); `pbi` is the PBI the text belongs to."""
        code = []

        def keep(match):
            code.append(match[0])
            return chr(0xE100 + len(code) - 1)

        text = CODE.sub(keep, text)
        text = LINK.sub(self._link, text)
        text = re.sub(rf'\b((?:AK|TF)-\d+-\d+)(-\d{{2}}{NEXT} bis )\1(?=-)', r'\1\2', text)  # "AK-12-01-02 bis AK-12-01-04"
        text = BRACKETS.sub(self._brackets, text)
        text = self._names(text, pbi)
        left = [found[0].replace(COMMENT, 'Verweis auf einen Kommentar') for found in LEFT.finditer(text)]
        return re.sub('[\ue100-\uf8ff]', lambda m: code[ord(m[0]) - 0xE100], text), left

    def _link(self, match):
        label, target = match.groups()
        if '#issuecomment-' in target or '#note_' in target:
            return COMMENT
        if re.match(r'https?://', target) and not (target + '/').startswith(self.project_url + '/'):
            return match[0]
        issue = re.match(r'#\d+(?= )', label)  # "[#12 Retoure](…)": the title says it already
        return issue[0] if issue else label

    @staticmethod
    def _brackets(match):
        """Drop what only refers to the background: "(AN-12)", "(AN-12, bestätigt; PBI-12-01)" keeps the PBI."""
        background = re.compile(rf'(?:{BACKGROUND})\b|{COMMENT}')
        if not background.search(match[1]):
            return match[0]
        parts = []
        for part in match[1].split(';'):
            if background.match(part.strip()):
                continue
            pieces = [p for p in part.split(',') if not background.fullmatch(p.strip())]
            parts.append(','.join(pieces).strip())
        return f' ({"; ".join(parts)})' if any(parts) else ''

    def _names(self, text, pbi):
        result, position = [], 0
        for match in KNOWN.finditer(text):
            if match.start() < position:
                continue
            result.append(text[position:match.start()])
            position = match.end()
            kind, owner, number, more, feature, first, siblings, issue = match.groups()
            if kind:
                replaced = self._criterion(kind, f'PBI-{owner}', number, more, pbi)
            elif feature:
                title = lambda n: f'„{self.names.pbi_title(f"PBI-{feature}-{n}")}“'
                replaced = 'PBI ' + title(first) + re.sub(r'-(\d{2})\b', lambda m: title(m[1]), siblings)
            else:
                replaced = f'Feature „{self.names.feature_title(int(issue))}“'
            result.append(replaced)
        return ''.join(result) + text[position:]

    def _criterion(self, kind, owner, number, more, pbi):
        places = self.names.positions(kind, owner)

        def place(n):
            identifier = f'{kind}-{owner[4:]}-{n}'
            if identifier not in places:
                raise AccessError(f'{identifier} wird erwähnt, steht aber nicht in {owner}.')
            return places[identifier]

        if 'bis' in more:
            # IDs keep their number when criteria move, so a range of IDs need not be a range of places.
            wanted, last = {place(number)}, number
            for joint, n in re.findall(r'(\w*)\W*-(\d{2})\b', more):
                place(n)
                wanted |= {p for i, p in places.items() if int(last if joint == 'bis' else n) <= int(i.split('-')[-1]) <= int(n)}
                last = n
            numbers = spans(sorted(wanted))
        else:
            numbers = str(place(number)) + re.sub(r'-(\d{2})\b', lambda m: str(place(m[1])), more)
        text = f'{WORDS[kind]} {numbers}'
        return text if owner == pbi else f'{text} aus PBI „{self.names.pbi_title(owner)}“'

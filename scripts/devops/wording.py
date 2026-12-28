"""Entfernt die internen IDs der Factory aus einem Text oder nennt die, die sich nicht entfernen lassen.

Feste Regeln, keine KI:

- Akzeptanzkriterien und Testfälle werden zu Nummern, zum Beispiel "Kriterium 2".
- PBIs und Features werden zu ihren Titeln.
- Verweise auf Annahmen, Regeln und Entscheidungen verschwinden samt ihren Klammern.
- Text in Backticks sind Beispieldaten des Produkts und bleiben, wie sie sind.
"""
from __future__ import annotations

import re

from factory_source.common import AccessError

CODE = re.compile(r'`[^`\n]*`')
LINK = re.compile(r'\[([^\]\n]*)\]\(([^)\s]*)\)')
BRACKETS = re.compile(r'\s*\(([^()]*)\)')
# Außerhalb der Factory kann niemand etwas davon nachschlagen.
BACKGROUND = r'(?:AN|R|B|Q|DEC|ADR|DEP|LAUF)-\d+(?:-\d+)*|[FID]\d+\.\d+'
NEXT = r'(?:\s*(?:,|und|oder|bis|bzw\.)\s*-\d{2}\b)*'  # "AK-12-01-02, -03 und -05"
CRITERION = rf'(AK|TF)-(\d+-\d+)-(\d+)({NEXT})'
PBI = rf'PBI-(\d+)-(\d+)({NEXT})'
FEATURE = r'(?<![\w&])#(\d+)\b'
KNOWN = re.compile(rf'\b{CRITERION}|\b{PBI}|{FEATURE}')
LEFT = re.compile(rf'\b(?:{BACKGROUND})\b|\b(?:AK|TF|PBI)-\d+(?:-\d+)*|{FEATURE}|\bBeitrag \d{{4,}}|\ue000')
COMMENT = '\ue000'  # steht für einen Link auf einen einzelnen Kommentar in der Quelle
WORDS = {'AK': 'Kriterium', 'TF': 'Testfall'}


def spans(numbers):
    """Fasst Nummern zusammen: [1, 2, 3, 5] wird "1 bis 3, 5".

    Args:
        numbers (list[int]): Sortierte Nummern.

    Returns:
        str: Die Kurzform.
    """
    groups = []
    for number in numbers:
        if groups and groups[-1][1] == number - 1:
            groups[-1][1] = number
        else:
            groups.append([number, number])
    return ', '.join(f'{a} bis {b}' if b > a else str(a) for a, b in groups)


class Wording:
    """Wendet die Regeln auf einen Text an."""

    def __init__(self, names, project_url):
        """Merkt sich, wer Titel und Nummern kennt.

        Args:
            names (export.Names): Beantwortet feature_title, pbi_title und positions.
            project_url (str): URL des Fachprojekts; Links dorthin sind intern.
        """
        self.names, self.project_url = names, project_url.rstrip('/')

    def clean(self, text, pbi=None):
        """Bereinigt einen Text.

        Args:
            text (str): Der zu verarbeitende Text.
            pbi (str | None): PBI, zu dem der Text gehört, zum Beispiel "PBI-12-01".

        Returns:
            tuple[str, list[str]]: Bereinigter Text und die IDs, die noch darin stehen.
        """
        code = []

        def keep(match):
            """Merkt sich ein Stück Code und liefert seinen Platzhalter.

            Args:
                match (re.Match): Fundstelle in Backticks.

            Returns:
                str: Ein einzelnes Platzhalterzeichen.
            """
            code.append(match[0])
            return chr(0xE100 + len(code) - 1)

        # Code in Backticks durch einzelne Platzhalterzeichen ersetzen und am Ende zurücksetzen.
        text = CODE.sub(keep, text)
        text = LINK.sub(self._link, text)
        text = re.sub(rf'\b((?:AK|TF)-\d+-\d+)(-\d{{2}}{NEXT} bis )\1(?=-)', r'\1\2', text)  # "AK-12-01-02 bis AK-12-01-04"
        text = BRACKETS.sub(self._brackets, text)
        text = self._names(text, pbi)
        left = [found[0].replace(COMMENT, 'Verweis auf einen Kommentar') for found in LEFT.finditer(text)]
        return re.sub('[\ue100-\uf8ff]', lambda m: code[ord(m[0]) - 0xE100], text), left

    def _link(self, match):
        """Behält Links nach außen; von internen Links bleibt nur der Text.

        Args:
            match (re.Match): Gefundener Markdown-Link.

        Returns:
            str: Der Ersatztext.
        """
        label, target = match.groups()
        if '#issuecomment-' in target or '#note_' in target:
            return COMMENT
        if re.match(r'https?://', target) and not (target + '/').startswith(self.project_url + '/'):
            return match[0]
        issue = re.match(r'#\d+(?= )', label)  # "[#12 Retoure](…)": Der Titel sagt es schon
        return issue[0] if issue else label

    @staticmethod
    def _brackets(match):
        """Entfernt aus Klammern, was nur auf Hintergründe verweist.

        "(AN-12)" verschwindet ganz. Von "(AN-12, bestätigt; PBI-12-01)" bleibt das PBI.

        Args:
            match (re.Match): Gefundene Klammer.

        Returns:
            str: Der Ersatztext.
        """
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
        """Ersetzt Kennungen von Kriterien, Testfällen, PBIs und Features durch Nummern und Titel.

        Args:
            text (str): Der zu verarbeitende Text.
            pbi (str | None): PBI, zu dem der Text gehört, zum Beispiel "PBI-12-01".

        Returns:
            str: Der Text mit lesbaren Namen.
        """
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
        """Beschreibt ein oder mehrere Kriterien, zum Beispiel "Kriterium 2 bis 4".

        Args:
            kind (str): "AK" oder "TF".
            owner (str): PBI, zu dem die Kriterien gehören.
            number (str): Letzter Teil der ersten Kennung.
            more (str): Weitere Kennungen in Kurzform, zum Beispiel ", -03 und -05".
            pbi (str | None): PBI, zu dem der Text gehört, zum Beispiel "PBI-12-01".

        Returns:
            str: Der Text; gehört das Kriterium zu einem anderen PBI, mit dessen Titel.

        Raises:
            AccessError: Wenn eine Kennung im PBI nicht vorkommt.
        """
        places = self.names.positions(kind, owner)

        def place(n):
            """Liefert die Nummer eines Kriteriums im PBI.

            Args:
                n (str): Letzter Teil der Kennung.

            Returns:
                int: Die Nummer.

            Raises:
                AccessError: Wenn es das Kriterium nicht gibt.
            """
            identifier = f'{kind}-{owner[4:]}-{n}'
            if identifier not in places:
                raise AccessError(f'{identifier} wird erwähnt, steht aber nicht in {owner}.')
            return places[identifier]

        if 'bis' in more:
            # IDs behalten ihre Nummer, wenn Kriterien wandern; ein Bereich von IDs muss deshalb kein
            # Bereich von Stellen sein.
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

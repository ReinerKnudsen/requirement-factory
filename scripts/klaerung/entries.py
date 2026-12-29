"""Findet heraus, wofür eine Kennung wie R-07 oder DEP-12 in PBIs und Fachmodellen steht.

Eine Kennung wird an genau drei Stellen festgelegt:

    | R-07 | Eine Retoure ist binnen 14 Tagen möglich. |      erste Zelle einer Tabellenzeile
    * Jede Retoure hat eine Kennung. (AK-12-01-03)          Ende eines Listenpunkts, samt Unterpunkten
    # PBI-12-01 Retoure annehmen                            Titel einer Datei

Alles andere erwähnt die Kennung nur.
"""
from __future__ import annotations

import re

ID = r'[A-Z]{1,3}-\d+(?:-\d+)*'
ROW_ID = re.compile(rf'\**({ID})\**')
ITEM_ID = re.compile(rf'^[-*] (.*?)\s*\(({ID})\)\s*$')
TITLE_ID = re.compile(rf'({ID})\b[: ]*(.*)')
UNESCAPED_PIPE = re.compile(r'(?<!\\)\|')


def cells(line):
    """Zerlegt eine Zeile einer Markdown-Tabelle in ihre Zellen.

    Args:
        line (str): Zeile mit senkrechten Strichen.

    Returns:
        list[str]: Inhalte der Zellen.
    """
    return [cell.replace('\\|', '|').strip() for cell in UNESCAPED_PIPE.split(line.strip().removeprefix('|').removesuffix('|'))]


def _row(head, row):
    """Schreibt eine Tabellenzeile mit ihren Spaltennamen: "**Regel:** Eine Retoure ist ...".

    Args:
        head (list[str]): Kopfzeile.
        row (list[str]): Zeile mit der Kennung.

    Returns:
        str: Markdown-Text.
    """
    return '\n\n'.join(f'**{name}:** {value}' if name else value for name, value in zip(head[1:], row[1:]) if value)


def _title(title, text):
    """Kürzt eine ganze Datei auf Titel und ersten Abschnitt; der sagt, wofür sie da ist.

    Args:
        title (str): Titel ohne Kennung.
        text (str): Inhalt der Datei.

    Returns:
        str: Markdown-Text.
    """
    section = re.search(r'^## .*\n([\s\S]*?)(?=^## |\Z)', text, re.MULTILINE)
    return '\n\n'.join(filter(None, [f'**{title}**' if title else '', section[1].strip() if section else '']))


def entries_of(text):
    """Sammelt alles, was eine Markdown-Datei festlegt.

    Args:
        text (str): Inhalt der Datei.

    Returns:
        dict[str, str]: Kennung und Erklärung.
    """
    found = {}
    lines = text.splitlines()
    if lines and lines[0].startswith('# '):
        title = TITLE_ID.match(lines[0][2:])
        if title:
            found[title[1]] = _title(title[2], text)
    head = None
    for index, line in enumerate(lines):
        if line.startswith('|'):
            row = cells(line)
            defined = ROW_ID.fullmatch(row[0])
            if head is None:
                head = row
            elif defined:
                found.setdefault(defined[1], _row(head, row))
            continue
        head = None
        item = ITEM_ID.match(line)
        if item:
            details = []
            for below in lines[index + 1:]:
                if not re.match(r'\s+\S', below):
                    break
                details.append(below)
            found.setdefault(item[2], '\n'.join([item[1], *details]))
    return found


def collect(files):
    """Sammelt die Kennungen mehrerer Dateien; bei doppelten gewinnt die erste Datei.

    Args:
        files (Iterable[tuple[str, str]]): Pfad und Text.

    Returns:
        dict[str, dict]: Je Kennung text, file und ref (Nummer des Features oder None).
    """
    found = {}
    for path, text in files:
        feature = re.match(r'pbis/feature-(\d+)/', path)
        for name, entry in entries_of(text).items():
            found.setdefault(name, {'text': entry, 'file': path.rsplit('/', 1)[-1], 'ref': feature and int(feature[1])})
    return found

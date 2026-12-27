"""Finds what an id such as R-07 or DEP-12 stands for in the PBIs and domain models.

Three places define an id:

    | R-07 | Eine Retoure ist binnen 14 Tagen möglich. |      first cell of a table row
    * Jede Retoure hat eine Kennung. (AK-12-01-03)          end of a list item, its sub-items belong to it
    # PBI-12-01 Retoure annehmen                            title of a file

Everything else only mentions the id.
"""
from __future__ import annotations

import re

ID = r'[A-Z]{1,3}-\d+(?:-\d+)*'
ROW_ID = re.compile(rf'\**({ID})\**')
ITEM_ID = re.compile(rf'^[-*] (.*?)\s*\(({ID})\)\s*$')
TITLE_ID = re.compile(rf'({ID})\b[: ]*(.*)')
UNESCAPED_PIPE = re.compile(r'(?<!\\)\|')


def cells(line):
    return [cell.replace('\\|', '|').strip() for cell in UNESCAPED_PIPE.split(line.strip().removeprefix('|').removesuffix('|'))]


def _row(head, row):
    """The cells below their column names: '**Regel:** Eine Retoure ist ...'."""
    return '\n\n'.join(f'**{name}:** {value}' if name else value for name, value in zip(head[1:], row[1:]) if value)


def _title(title, text):
    """Of a whole file only the title and its first section, which says what it is for."""
    section = re.search(r'^## .*\n([\s\S]*?)(?=^## |\Z)', text, re.MULTILINE)
    return '\n\n'.join(filter(None, [f'**{title}**' if title else '', section[1].strip() if section else '']))


def entries_of(text):
    """{id: text} of everything this Markdown file defines."""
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
    """{id: {text, file, ref}} from (path, text) pairs; the first file that defines an id wins."""
    found = {}
    for path, text in files:
        feature = re.match(r'pbis/feature-(\d+)/', path)
        for name, entry in entries_of(text).items():
            found.setdefault(name, {'text': entry, 'file': path.rsplit('/', 1)[-1], 'ref': feature and int(feature[1])})
    return found

"""The page with copy buttons: one file, no network access, works by double click."""
from __future__ import annotations

from html import escape
import re

BULLET = re.compile(r'( *)([*-]|\d+\.) +(.*)')
CELL = re.compile(r'(?<!\\)\|')
FIELDS = (('Title', 'title'), ('Description', 'description'), ('Acceptance Criteria', 'criteria'), ('Testfälle', 'tests'))


def inline(text):
    def code(match):
        # HTML would swallow the spaces of a test value such as `  Am   Markt `.
        return '<code>' + re.sub(r'^ | $|(?<= ) | (?= )', '\u00a0', match[1]) + '</code>'

    text = escape(text.replace(r'\|', '|'), quote=False)
    parts = re.split(r'(`[^`]*`)', text)
    for index in range(0, len(parts), 2):
        part = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', parts[index])
        parts[index] = re.sub(r'\[([^\]]*)\]\((https?://[^)\s"]*)\)', r'<a href="\2">\1</a>', part)
    return ''.join(re.sub(r'`([^`]*)`', code, p) if i % 2 else p for i, p in enumerate(parts))


def bullets(lines):
    """Nested lists from (indent, marker, text)."""
    tag = 'ol' if lines[0][1][0].isdigit() else 'ul'
    result, index = [f'<{tag}>'], 0
    while index < len(lines):
        end = index + 1
        while end < len(lines) and lines[end][0] > lines[index][0]:
            end += 1
        below = bullets(lines[index + 1:end]) if end > index + 1 else ''
        result.append(f'<li>{inline(lines[index][2])}{below}</li>')
        index = end
    return ''.join(result) + f'</{tag}>'


def table(lines):
    rows = [[cell.strip() for cell in CELL.split(line.strip())[1:-1]] for line in lines]
    head, body = rows[0], [r for r in rows[1:] if not all(re.fullmatch(r':?-+:?', c) for c in r)]
    style = ' style="border:1px solid #999;padding:4px;text-align:left;vertical-align:top"'
    line = lambda row, tag: '<tr>' + ''.join(f'<{tag}{style}>{inline(c)}</{tag}>' for c in row) + '</tr>'
    return '<table style="border-collapse:collapse">' + line(head, 'th') + ''.join(line(r, 'td') for r in body) + '</table>'


def to_html(markdown):
    """The few Markdown forms PBIs use: paragraphs, headings, nested lists, tables, code, bold, links."""
    result = []
    for block in re.split(r'\n\s*\n', markdown.strip()):
        kind, lines = None, []

        def close():
            if kind == 'list':
                result.append(bullets(lines))
            elif kind == 'table':
                result.append(table(lines))
            elif lines:
                result.append(f'<p>{inline(" ".join(lines))}</p>')

        for line in block.splitlines():
            bullet = BULLET.fullmatch(line)
            now = 'list' if bullet else 'table' if line.startswith('|') else 'heading' if line.startswith('#') else 'text'
            if kind == 'list' and now == 'text' and line.startswith(' '):  # a wrapped list entry
                lines[-1] = (*lines[-1][:2], lines[-1][2] + ' ' + line.strip())
                continue
            if now != kind:
                close()
                kind, lines = now, []
            if now == 'heading':
                result.append(f'<h3>{inline(line.lstrip("# "))}</h3>')
            else:
                lines.append((len(bullet[1]), bullet[2], bullet[3]) if bullet else line.strip())
        close()
    return ''.join(result)


def render(feature, commit, items):
    entries = []
    for number, item in enumerate(items, 1):
        fields = []
        for label, name in FIELDS:
            text = getattr(item, name)
            shown = f'<p>{inline(text)}</p>' if name == 'title' else to_html(text)
            fields.append(f'<section><header><h3>{label}</h3><button type="button">Kopieren</button></header>'
                          f'<div class="field">{shown}</div><textarea hidden readonly>{escape(text)}</textarea></section>')
        entries.append(f'<details{" open" if number == 1 else ""}><summary>{number}. {inline(item.title)}</summary>{"".join(fields)}</details>')
    return PAGE.replace('@FEATURE@', escape(feature)).replace('@COMMIT@', escape(commit[:7])).replace('@ITEMS@', ''.join(entries))


PAGE = '''<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>@FEATURE@ für Azure DevOps</title>
<style>
  :root { color-scheme: light dark; }
  body { font: 16px/1.5 system-ui, sans-serif; max-width: 60rem; margin: 2rem auto; padding: 0 1rem; }
  details { border: 1px solid #8886; border-radius: 8px; margin: 1rem 0; padding: .75rem 1rem; }
  summary { cursor: pointer; font-size: 1.1rem; font-weight: 600; }
  section { margin: 1rem 0; }
  header { display: flex; align-items: center; gap: 1rem; }
  header h3 { margin: 0; font-size: 1rem; }
  button { font: inherit; padding: .2rem .8rem; cursor: pointer; }
  .field { border-left: 3px solid #8886; margin-top: .5rem; padding: .1rem 1rem; overflow-x: auto; }
</style>
</head>
<body>
<h1>@FEATURE@</h1>
<p>Lege je Abschnitt ein PBI unter dem Feature in Azure DevOps an und kopiere die Felder einzeln hinein.
Interne IDs sind entfernt. Stand im Repository: @COMMIT@.</p>
@ITEMS@
<script>
  // Both forms go into the clipboard: formatted text for rich-text fields, Markdown for Markdown fields.
  function copy(section) {
    const html = section.querySelector('.field').innerHTML
    const text = section.querySelector('textarea').value
    const fill = event => {
      event.clipboardData.setData('text/html', html)
      event.clipboardData.setData('text/plain', text)
      event.preventDefault()
    }
    document.addEventListener('copy', fill, { once: true })
    const done = document.execCommand('copy')
    document.removeEventListener('copy', fill)
    return done
  }
  for (const button of document.querySelectorAll('button')) {
    button.addEventListener('click', () => {
      button.textContent = copy(button.closest('section')) ? 'Kopiert ✓' : 'Bitte von Hand markieren'
    })
  }
</script>
</body>
</html>
'''

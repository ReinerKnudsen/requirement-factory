#!/usr/bin/env python3
"""What a worker run used: model, tokens and cost, kept per run and summed per feature (issue 15).

Every run becomes one small JSON file on the branch factory/verbrauch of the product repo. A branch of
its own leaves main and the issues alone, starts no worker and works with every Git host. Each run has
its own file, so two runs can never overwrite each other.

In a product folder:

    python3 factory_usage.py                 # one line per feature
    python3 factory_usage.py --feature 13    # every run of feature 13
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import factory_models as models

BRANCH = 'factory/verbrauch'
REMOTE_REF = f'refs/remotes/origin/{BRANCH}'
TIMEOUT = 60  # seconds for one Git call
PUSH_ATTEMPTS = 4  # another run may have added its file in the meantime


@dataclass
class Usage:
    """What the engine reported. A field stays None if it did not say; that is not the same as 0."""
    models: list[str] = field(default_factory=list)
    input_tokens: int | None = None   # all tokens read, cached ones included
    cached_tokens: int | None = None  # the part of them that came from the cache
    output_tokens: int | None = None
    cost_usd: float | None = None     # an estimate of the engine, not a bill


@dataclass(frozen=True)
class Run:
    """What the dispatcher knows about a run before it starts."""
    root: Path                  # the product repo
    task: str                   # the mode, for example 'design-review'
    features: tuple[int, ...]   # one issue, or several for the Integrator
    choice: object = None       # factory_models.Choice: model, level and reason


def read(log):
    """The usage in the JSON lines of one run of Claude Code or Codex.

    Claude ends with one `result` event that holds the totals of every model it used.
    Codex reports the tokens of each turn and no cost.
    """
    usage = Usage()
    for line in log.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue  # warnings of the CLI are plain text
        if not isinstance(event, dict):
            continue
        kind = event.get('type')
        if kind == 'system' and event.get('subtype') == 'init' and event.get('model'):
            usage.models = [event['model']]
        elif kind == 'result':
            _read_claude(usage, event)
        elif kind == 'turn.completed':
            _read_codex(usage, event.get('usage') or {})
    return usage


def _read_claude(usage, event):
    per_model = event.get('modelUsage') or {}
    if per_model:
        usage.models = sorted(per_model)
        totals = per_model.values()
        usage.cached_tokens = sum(m.get('cacheReadInputTokens', 0) for m in totals)
        usage.input_tokens = usage.cached_tokens + sum(
            m.get('inputTokens', 0) + m.get('cacheCreationInputTokens', 0) for m in totals)
        usage.output_tokens = sum(m.get('outputTokens', 0) for m in totals)
    cost = event.get('total_cost_usd')
    # A run that never reached the model reports 0 $; that says nothing.
    if cost is not None and (cost or per_model):
        usage.cost_usd = round(cost, 4)


def _read_codex(usage, turn):
    for name, key in (('input_tokens', 'input_tokens'), ('cached_tokens', 'cached_input_tokens'),
                      ('output_tokens', 'output_tokens')):
        if key in turn:
            setattr(usage, name, (getattr(usage, name) or 0) + turn[key])


def entry(run, *, run_id, role, engine, log, seconds, ok):
    usage, choice = read(log), run.choice
    if choice:
        usage.models = usage.models or [choice.model]  # Codex does not name it
        if usage.cost_usd is None and usage.input_tokens is not None and choice.price:
            usage.cost_usd = cost(usage, choice.price)
    return {'version': 1, 'at': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'run': run_id,
            'features': list(run.features), 'role': role, 'task': run.task, 'engine': engine,
            **asdict(usage), 'level': choice and choice.level, 'why': choice and choice.why,
            'seconds': round(seconds), 'ok': ok}


def cost(usage, price):
    """From the price table; without a price for cached tokens they count like new ones."""
    cached = usage.cached_tokens or 0
    dollars = ((usage.input_tokens - cached) * price['input'] + cached * price.get('cached', price['input'])
               + usage.output_tokens * price['output'])
    return round(dollars / 1_000_000, 4)


# --- showing ----------------------------------------------------------------------------------------
def number(value):
    """German thousands: 1234567 -> '1.234.567'."""
    return f'{value:,}'.replace(',', '.')


def money(value):
    return f'{value:.2f} $'.replace('.', ',')


def line(row):
    """One run in one sentence, for the log and the summary of a CI run."""
    parts = [row['role'], ', '.join(f'#{n}' for n in row['features']), row['task'],
             ' + '.join(row['models']) or f'{row["engine"]}, Modell nicht gemeldet']
    if row.get('why'):
        parts.append(f'Stufe {row["level"]}: {row["why"]}')
    if row['input_tokens'] is None:
        parts.append('kein Verbrauch gemeldet')
    else:
        parts.append(f'{number(row["input_tokens"])} Tokens gelesen (davon {number(row["cached_tokens"] or 0)} aus dem Cache), '
                     f'{number(row["output_tokens"])} geschrieben')
    if row['cost_usd'] is not None:
        parts.append(f'etwa {money(row["cost_usd"])}')
    if not row['ok']:
        parts.append('fehlgeschlagen')
    return ' · '.join(parts)


def total(rows):
    """'4 Läufe · 1.234.000 Tokens · etwa 3,20 $', and how many runs the sums leave out."""
    if not rows:
        return ''
    text = f'{len(rows)} {"Lauf" if len(rows) == 1 else "Läufe"}'
    counted = [r for r in rows if r['input_tokens'] is not None]
    if counted:
        text += f' · {number(sum(r["input_tokens"] + r["output_tokens"] for r in counted))} Tokens'
    priced = [r['cost_usd'] for r in rows if r['cost_usd'] is not None]
    if priced:
        text += f' · etwa {money(sum(priced))}'
        if len(priced) < len(rows):
            text += f' (Kosten von {len(priced)} {"Lauf" if len(priced) == 1 else "Läufen"})'
    return text


def of_feature(rows, iid):
    """The runs that belong to this feature alone; shared runs of the Integrator are not split."""
    return [r for r in rows if r['features'] == [iid]]


def overview(rows):
    single = sorted({r['features'][0] for r in rows if len(r['features']) == 1})
    lines = [f'Feature #{iid}: {total(of_feature(rows, iid))}' for iid in single]
    shared = [r for r in rows if len(r['features']) != 1]
    if shared:
        lines.append(f'Über mehrere Features: {total(shared)}')
    if rows:
        lines.append(f'Gesamt: {total(rows)}')
    return '\n'.join(lines) or 'Noch keine Läufe festgehalten.'


# --- keeping ----------------------------------------------------------------------------------------
def git(root, *args, env=None, text=None, check=True):
    return subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True, encoding='utf-8',
                          input=text, timeout=TIMEOUT, check=check,
                          env={**os.environ, 'GIT_TERMINAL_PROMPT': '0', **(env or {})})


def fetch(root):
    """False if the branch does not exist yet or the server cannot be reached."""
    return git(root, 'fetch', '--quiet', 'origin', f'+refs/heads/{BRANCH}:{REMOTE_REF}', check=False).returncode == 0


def _identity(root):
    """The configured Git identity; a fallback where there is none."""
    if git(root, 'config', 'user.email', check=False).stdout.strip():
        return {}
    return {f'GIT_{who}_{what}': value for who in ('AUTHOR', 'COMMITTER')
            for what, value in (('NAME', 'Requirement Factory'), ('EMAIL', 'factory@localhost'))}


def record(root, row):
    """Add the run as one file to the branch and push it, without touching any working folder."""
    path = f'runs/{row["at"][:7]}/{row["at"].replace(":", "")}-{row["run"]}.json'
    blob = git(root, 'hash-object', '-w', '--stdin', text=json.dumps(row, ensure_ascii=False, indent=2) + '\n').stdout.strip()
    for _ in range(PUSH_ATTEMPTS):
        parent = git(root, 'rev-parse', '--verify', '--quiet', REMOTE_REF).stdout.strip() if fetch(root) else None
        with tempfile.TemporaryDirectory() as temp:
            index = {'GIT_INDEX_FILE': str(Path(temp) / 'index')}
            if parent:
                git(root, 'read-tree', parent, env=index)
            git(root, 'update-index', '--add', '--cacheinfo', f'100644,{blob},{path}', env=index)
            tree = git(root, 'write-tree', env=index).stdout.strip()
        commit = git(root, 'commit-tree', tree, *(['-p', parent] if parent else []), '-m', f'Verbrauch: {line(row)}',
                     env=_identity(root)).stdout.strip()
        pushed = git(root, 'push', '--quiet', 'origin', f'{commit}:refs/heads/{BRANCH}', check=False)
        if pushed.returncode == 0:
            git(root, 'update-ref', REMOTE_REF, commit)
            return
    raise RuntimeError(pushed.stderr.strip() or 'Push abgelehnt')


def entries(root, ref=REMOTE_REF):
    """All recorded runs of the branch, oldest first; [] if there is no branch yet."""
    found = git(root, 'ls-tree', '-r', '--name-only', ref, 'runs/', check=False)
    names = found.stdout.split() if found.returncode == 0 else []
    if not names:
        return []
    # One Git process for all files.
    asked = ''.join(f'{ref}:{name}\n' for name in names)
    done = subprocess.run(['git', '-C', str(root), 'cat-file', '--batch'], input=asked.encode(),
                          capture_output=True, timeout=TIMEOUT, check=True).stdout
    rows, start = [], 0
    while start < len(done):
        header_end = done.index(b'\n', start)
        size = int(done[start:header_end].split()[2])
        rows.append(json.loads(done[header_end + 1:header_end + 1 + size]))
        start = header_end + size + 2  # a newline follows every file
    return sorted(rows, key=lambda r: r['at'])


def report(run, **facts):
    """Print, summarise and keep what a run used. Never fails: measuring must not cost a worker run."""
    try:
        row = entry(run, **facts)
        print(f'Verbrauch: {line(row)}', flush=True)
        summary = os.environ.get('GITHUB_STEP_SUMMARY')  # the page of a GitHub Actions run
        if summary:
            with open(summary, 'a', encoding='utf-8') as file:
                file.write(f'- {line(row)}\n')
        record(run.root, row)
    except Exception as error:
        print(f'Hinweis: Der Verbrauch wurde nicht festgehalten ({error}).', file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--project-root', type=Path, default=Path.cwd(), help='Ordner des Fachprojekts; ohne Angabe der aktuelle')
    parser.add_argument('--feature', type=int, help='Nur die Läufe dieses Features, einzeln')
    args = parser.parse_args(argv)
    if not fetch(args.project_root):
        print('Hinweis: Kein neuer Stand vom Server; gezeigt wird, was lokal vorliegt.', file=sys.stderr)
    rows = entries(args.project_root)
    if args.feature is None:
        print(overview(rows))
    else:
        rows = of_feature(rows, args.feature)
        print('\n'.join([*(f'{r["at"][:16].replace("T", " ")} UTC · {line(r)}' for r in rows),
                         total(rows) or 'Noch keine Läufe festgehalten.']))
    if models.review_due():
        print(f'\nHinweis: {models.review_due()}')
    return 0


if __name__ == '__main__':
    sys.exit(main())

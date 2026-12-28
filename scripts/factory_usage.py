#!/usr/bin/env python3
"""Hält fest, was ein Worker-Lauf verbraucht hat: Modell, Tokens und Kosten (Issue 15).

Jeder Lauf wird zu einer kleinen JSON-Datei auf dem Branch factory/verbrauch des Fachprojekts. Ein
eigener Branch lässt main und die Issues in Ruhe, startet keinen Worker und funktioniert mit jedem
Git-Host. Weil jeder Lauf eine eigene Datei hat, überschreiben sich zwei Läufe nie.

Im Ordner des Fachprojekts:

    python3 factory_usage.py                 # eine Zeile je Feature
    python3 factory_usage.py --feature 13    # jeder Lauf von Feature 13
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
TIMEOUT = 60  # Sekunden für einen Git-Aufruf
PUSH_ATTEMPTS = 4  # ein anderer Lauf kann seine Datei inzwischen ergänzt haben


@dataclass
class Usage:
    """Was die KI gemeldet hat. None heißt "nicht gemeldet" und ist etwas anderes als 0."""
    models: list[str] = field(default_factory=list)
    input_tokens: int | None = None   # alle gelesenen Tokens, auch die aus dem Cache
    cached_tokens: int | None = None  # der Teil davon, der aus dem Cache kam
    output_tokens: int | None = None
    cost_usd: float | None = None     # eine Schätzung der KI, keine Rechnung


@dataclass(frozen=True)
class Run:
    """Was der Dispatcher schon vor dem Start über einen Lauf weiß."""
    root: Path                  # das Fachprojekt
    task: str                   # Art des Laufs, zum Beispiel 'design-review'
    features: tuple[int, ...]   # ein Issue, beim Integrator mehrere
    choice: object = None       # factory_models.Choice: Modell, Stufe und Begründung


def read(log):
    """Liest den Verbrauch aus der Ausgabe von Claude Code oder Codex.

    Claude meldet am Ende ein Ereignis "result" mit den Summen aller verwendeten Modelle.
    Codex meldet die Tokens je Runde und keine Kosten.

    Args:
        log (str): Ausgabe der KI als JSON-Zeilen.

    Returns:
        Usage: Der Verbrauch.
    """
    usage = Usage()
    for line in log.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue  # Warnungen des Programms sind einfacher Text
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
    """Übernimmt die Summen aus dem Abschlussereignis von Claude in usage.

    Args:
        usage (Usage): Verbrauch des Laufs.
        event (dict): Ereignis vom Typ "result".
    """
    per_model = event.get('modelUsage') or {}
    if per_model:
        usage.models = sorted(per_model)
        totals = per_model.values()
        usage.cached_tokens = sum(m.get('cacheReadInputTokens', 0) for m in totals)
        usage.input_tokens = usage.cached_tokens + sum(
            m.get('inputTokens', 0) + m.get('cacheCreationInputTokens', 0) for m in totals)
        usage.output_tokens = sum(m.get('outputTokens', 0) for m in totals)
    cost = event.get('total_cost_usd')
    # Ein Lauf, der das Modell nie erreicht hat, meldet 0 $; das sagt nichts aus.
    if cost is not None and (cost or per_model):
        usage.cost_usd = round(cost, 4)


def _read_codex(usage, turn):
    """Addiert die Tokens einer Codex-Runde zu usage.

    Args:
        usage (Usage): Verbrauch des Laufs.
        turn (dict): Angaben zum Verbrauch dieser Runde.
    """
    for name, key in (('input_tokens', 'input_tokens'), ('cached_tokens', 'cached_input_tokens'),
                      ('output_tokens', 'output_tokens')):
        if key in turn:
            setattr(usage, name, (getattr(usage, name) or 0) + turn[key])


def entry(run, *, run_id, role, engine, log, seconds, ok):
    """Baut den Eintrag, der als Datei festgehalten wird.

    Args:
        run (Run): Was schon vor dem Lauf bekannt war.
        run_id (str): Lauf-ID aus dem Journal (factory_activity).
        role (str): Name der Rolle.
        engine (str): KI, die arbeitet: "codex", "claude" oder "mistral".
        log (str): Ausgabe der KI als JSON-Zeilen.
        seconds (float): Dauer des Laufs.
        ok (bool): True, wenn der Lauf gelungen ist.

    Returns:
        dict: Alle Angaben zum Lauf.
    """
    usage, choice = read(log), run.choice
    if choice:
        usage.models = usage.models or [choice.model]  # Codex nennt es nicht
        if usage.cost_usd is None and usage.input_tokens is not None and choice.price:
            usage.cost_usd = cost(usage, choice.price)
    return {'version': 1, 'at': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'run': run_id,
            'features': list(run.features), 'role': role, 'task': run.task, 'engine': engine,
            **asdict(usage), 'level': choice and choice.level, 'why': choice and choice.why,
            'seconds': round(seconds), 'ok': ok}


def cost(usage, price):
    """Berechnet die Kosten aus der Preistabelle.

    Ohne eigenen Preis für Tokens aus dem Cache zählen sie wie neue.

    Args:
        usage (Usage): Verbrauch des Laufs.
        price (dict): Dollar je Million Tokens: input, output und wahlweise cached.

    Returns:
        float: Kosten in Dollar.
    """
    cached = usage.cached_tokens or 0
    dollars = ((usage.input_tokens - cached) * price['input'] + cached * price.get('cached', price['input'])
               + usage.output_tokens * price['output'])
    return round(dollars / 1_000_000, 4)


# --- Anzeigen ---------------------------------------------------------------------------------------
def number(value):
    """Schreibt eine Zahl mit deutschen Tausenderpunkten: 1234567 wird "1.234.567".

    Args:
        value (int): Die Zahl.

    Returns:
        str: Der Text.
    """
    return f'{value:,}'.replace(',', '.')


def money(value):
    """Schreibt einen Betrag: 3.2 wird "3,20 $".

    Args:
        value (float): Betrag in Dollar.

    Returns:
        str: Der Text.
    """
    return f'{value:.2f} $'.replace('.', ',')


def line(row):
    """Beschreibt einen Lauf in einer Zeile, für Protokoll und Übersicht.

    Args:
        row (dict): Ein festgehaltener Lauf (siehe entry).

    Returns:
        str: Rolle, Feature, Modell, Tokens und Kosten.
    """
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
    """Fasst Läufe zusammen: "4 Läufe · 1.234.000 Tokens · etwa 3,20 $".

    Fehlen zu manchen Läufen die Kosten, sagt der Text, für wie viele die Summe gilt.

    Args:
        rows (list[dict]): Festgehaltene Läufe (siehe entry).

    Returns:
        str: Die Zusammenfassung; leer ohne Läufe.
    """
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
    """Wählt die Läufe, die nur zu diesem Feature gehören; Läufe des Integrators werden nicht aufgeteilt.

    Args:
        rows (list[dict]): Festgehaltene Läufe (siehe entry).
        iid (int): Nummer des Feature-Issues.

    Returns:
        list[dict]: Die Läufe des Features.
    """
    return [r for r in rows if r['features'] == [iid]]


def overview(rows):
    """Baut die Übersicht mit einer Zeile je Feature und einer Gesamtsumme.

    Args:
        rows (list[dict]): Festgehaltene Läufe (siehe entry).

    Returns:
        str: Mehrzeiliger Text.
    """
    single = sorted({r['features'][0] for r in rows if len(r['features']) == 1})
    lines = [f'Feature #{iid}: {total(of_feature(rows, iid))}' for iid in single]
    shared = [r for r in rows if len(r['features']) != 1]
    if shared:
        lines.append(f'Über mehrere Features: {total(shared)}')
    if rows:
        lines.append(f'Gesamt: {total(rows)}')
    return '\n'.join(lines) or 'Noch keine Läufe festgehalten.'


# --- Festhalten -------------------------------------------------------------------------------------
def git(root, *args, env=None, text=None, check=True):
    """Führt einen Git-Befehl aus, ohne nach einem Passwort zu fragen.

    Args:
        root (Path): Wurzelordner des Fachprojekts.
        *args (str): Git-Befehl mit Argumenten.
        env (dict | None): Zusätzliche Umgebungsvariablen.
        text (str | None): Text für die Standardeingabe.
        check (bool): True bricht bei einem Fehler ab.

    Returns:
        CompletedProcess: Exitcode und Ausgabe.
    """
    return subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True, encoding='utf-8',
                          input=text, timeout=TIMEOUT, check=check,
                          env={**os.environ, 'GIT_TERMINAL_PROMPT': '0', **(env or {})})


def fetch(root):
    """Holt den Branch mit den Verbrauchsdaten vom Server.

    Args:
        root (Path): Wurzelordner des Fachprojekts.

    Returns:
        bool: False, wenn es ihn noch nicht gibt oder der Server nicht erreichbar ist.
    """
    return git(root, 'fetch', '--quiet', 'origin', f'+refs/heads/{BRANCH}:{REMOTE_REF}', check=False).returncode == 0


def _identity(root):
    """Liefert einen Ersatznamen für Commits, falls Git keinen Namen kennt.

    Args:
        root (Path): Wurzelordner des Fachprojekts.

    Returns:
        dict[str, str]: Umgebungsvariablen für Git; leer, wenn eine Identität eingerichtet ist.
    """
    if git(root, 'config', 'user.email', check=False).stdout.strip():
        return {}
    return {f'GIT_{who}_{what}': value for who in ('AUTHOR', 'COMMITTER')
            for what, value in (('NAME', 'Requirement Factory'), ('EMAIL', 'factory@localhost'))}


def record(root, row):
    """Ergänzt den Lauf als Datei auf dem Branch und pusht ihn, ohne einen Arbeitsordner zu berühren.

    Der Commit entsteht direkt in der Git-Datenbank: Inhalt ablegen (hash-object), Dateiliste bauen
    (update-index, write-tree), Commit anlegen (commit-tree), pushen. War ein anderer Lauf
    schneller, beginnt der Vorgang mit dessen Stand von vorn.

    Args:
        root (Path): Wurzelordner des Fachprojekts.
        row (dict): Ein festgehaltener Lauf (siehe entry).

    Raises:
        RuntimeError: Wenn der Push auch nach mehreren Versuchen abgelehnt wird.
    """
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
    """Liest alle festgehaltenen Läufe.

    Args:
        root (Path): Wurzelordner des Fachprojekts.
        ref (str): Branch oder Commit, in dem gelesen wird.

    Returns:
        list[dict]: Läufe, älteste zuerst; leer, wenn es den Branch noch nicht gibt.
    """
    found = git(root, 'ls-tree', '-r', '--name-only', ref, 'runs/', check=False)
    names = found.stdout.split() if found.returncode == 0 else []
    if not names:
        return []
    # Ein einziger Git-Prozess für alle Dateien.
    asked = ''.join(f'{ref}:{name}\n' for name in names)
    done = subprocess.run(['git', '-C', str(root), 'cat-file', '--batch'], input=asked.encode(),
                          capture_output=True, timeout=TIMEOUT, check=True).stdout
    rows, start = [], 0
    while start < len(done):
        header_end = done.index(b'\n', start)
        size = int(done[start:header_end].split()[2])
        rows.append(json.loads(done[header_end + 1:header_end + 1 + size]))
        start = header_end + size + 2  # nach jeder Datei folgt ein Zeilenumbruch
    return sorted(rows, key=lambda r: r['at'])


def report(run, **facts):
    """Gibt den Verbrauch eines Laufs aus und hält ihn fest.

    Scheitert das, erscheint nur ein Hinweis: Das Messen darf nie einen Worker-Lauf kosten.

    Args:
        run (Run): Was schon vor dem Lauf bekannt war.
        **facts (Any): Übrige Angaben für entry().
    """
    try:
        row = entry(run, **facts)
        print(f'Verbrauch: {line(row)}', flush=True)
        summary = os.environ.get('GITHUB_STEP_SUMMARY')  # die Seite eines Laufs in GitHub Actions
        if summary:
            with open(summary, 'a', encoding='utf-8') as file:
                file.write(f'- {line(row)}\n')
        record(run.root, row)
    except Exception as error:
        print(f'Hinweis: Der Verbrauch wurde nicht festgehalten ({error}).', file=sys.stderr)


def main(argv=None):
    """Zeigt den Verbrauch je Feature oder die einzelnen Läufe eines Features.

    Args:
        argv (list[str] | None): Argumente der Kommandozeile; None bedeutet: die echten aus sys.argv.

    Returns:
        int: Exitcode, immer 0.
    """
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

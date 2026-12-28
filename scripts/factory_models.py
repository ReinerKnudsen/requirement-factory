"""Which model a worker gets (issue 15). The assignment is data in models.json, not code.

Task (the dispatcher's mode) -> level (simple, standard, hard) -> model of the project's engine,
or of the engine the project names for this task.
A product repo may adjust this with factory-models.json next to factory-source.json, and only there
may it allow a second engine:

    {"providers": ["claude", "mistral"],
     "tasks": {"junior": {"provider": "mistral", "level": "simple"}},
     "levels": {"codex": {"hard": {"model": "gpt-6.2-astra", "effort": "medium"}}},
     "models": {"gpt-6.2-astra": {"released": true, "price": {"input": 8, "output": 40}}}}

No AI chooses the model: the mode already says how hard the task is.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
import json
from pathlib import Path

TABLE = Path(__file__).resolve().parents[1] / 'models.json'
OVERRIDE = 'factory-models.json'
LEVELS = ('simple', 'standard', 'hard')
EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')


@dataclass(frozen=True)
class Choice:
    level: str
    model: str
    effort: str
    why: str
    fallback: str | None = None
    price: dict | None = None  # $ per million tokens: input, output and optionally cached
    engine: str | None = None  # the provider that runs this task


def read(path):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except ValueError as error:
        raise ValueError(f'{path.name} ist kein gültiges JSON: {error}') from None


def override(root):
    path = Path(root) / OVERRIDE
    if not path.is_file():
        return {}
    own = read(path)
    unknown = set(own) - {'providers', 'tasks', 'levels', 'models'}
    if unknown:  # a typo must not silently change nothing
        raise ValueError(f'{OVERRIDE}: unbekannte Angabe {", ".join(sorted(unknown))}.')
    return own


def load(root):
    """The table of the factory with the adjustments of this product repo."""
    table, own = read(TABLE), override(root)
    for task, values in own.get('tasks', {}).items():
        if task not in table['tasks']:
            raise ValueError(f'{OVERRIDE}: unbekannte Aufgabe {task}.')
        table['tasks'][task] = {**table['tasks'][task], **values}
    for engine, levels in own.get('levels', {}).items():
        table['levels'][engine] = {**table['levels'].get(engine, {}), **levels}
    table['models'].update(own.get('models', {}))
    return table


def provider(root, engine, task, table=None):
    """The engine of this task: its own if the project names one, else the project's."""
    return (table or load(root))['tasks'][task].get('provider', engine)


def choose(root, engine, task, table=None):
    table = table or load(root)
    assigned = table['tasks'][task]
    engine = provider(root, engine, task, table)
    if assigned['level'] not in LEVELS:
        raise ValueError(f'Aufgabe {task}: Stufe ist {", ".join(LEVELS)}, nicht {assigned["level"]}.')
    level = table['levels'].get(engine, {}).get(assigned['level'])
    if not level:
        raise ValueError(f'Kein Modell für {engine}, Stufe {assigned["level"]}.')
    if level.get('effort') not in EFFORTS:
        raise ValueError(f'{engine}, Stufe {assigned["level"]}: effort ist {", ".join(EFFORTS)}.')
    for name in filter(None, (level['model'], level.get('fallback'))):
        if not table['models'].get(name, {}).get('released'):
            raise ValueError(f'Das Modell {name} ist nicht bekannt oder nicht freigegeben (models.json).')
    return Choice(assigned['level'], level['model'], level['effort'], assigned['why'], level.get('fallback'),
                  table['models'][level['model']].get('price'), engine)


def check(root, engine, project_engine):
    """Refuse a provider the project has not allowed, and a table with gaps, before the first run."""
    table = load(root)
    for used in {engine, *providers(root, engine, table)}:
        allowed = override(root).get('providers') or [project_engine]
        if used not in allowed:
            raise ValueError(f'Der Anbieter {used} ist für dieses Projekt nicht erlaubt. '
                             f'Erlaubt: {", ".join(allowed)}; erweitern in {OVERRIDE}.')
    for task in table['tasks']:
        choose(root, engine, task, table)
    return table


def providers(root, engine, table=None):
    """All engines the tasks of this project run with."""
    table = table or load(root)
    return sorted({provider(root, engine, task, table) for task in table['tasks']})


def review_due(today=None):
    """A reminder once the table is older than its review interval, else ''."""
    table = read(TABLE)
    reviewed = date.fromisoformat(table['reviewed'])
    if (today or date.today()) <= reviewed + timedelta(days=table['review_after_days']):
        return ''
    return (f'Die Modelltabelle wurde zuletzt am {reviewed:%d.%m.%Y} geprüft. Bitte Modelle, Preise und '
            'Verbrauch prüfen (label-automatisierung.md, „Modelltabelle pflegen“).')

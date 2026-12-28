"""Wählt das Modell für einen Worker (Issue 15). Die Zuordnung steht in models.json, nicht im Code.

Der Weg vom Auftrag zum Modell: Aufgabe (Art des Laufs im Dispatcher) -> Stufe (simple, standard,
hard) -> Modell der KI des Projekts oder der KI, die das Projekt für diese Aufgabe nennt.

Ein Fachprojekt kann das mit factory-models.json neben factory-source.json anpassen. Nur dort
lässt sich auch eine zweite KI erlauben:

    {"providers": ["claude", "mistral"],
     "tasks": {"junior": {"provider": "mistral", "level": "simple"}},
     "levels": {"codex": {"hard": {"model": "gpt-6.2-astra", "effort": "medium"}}},
     "models": {"gpt-6.2-astra": {"released": true, "price": {"input": 8, "output": 40}}}}

Keine KI wählt das Modell: Die Art des Laufs sagt schon, wie schwer die Aufgabe ist.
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
    """Die Auswahl für einen Lauf: Stufe, Modell, Aufwand, Begründung und Preis."""
    level: str
    model: str
    effort: str
    why: str
    fallback: str | None = None
    price: dict | None = None  # Dollar je Million Tokens: input, output und wahlweise cached
    engine: str | None = None  # die KI, die diese Aufgabe ausführt


def read(path):
    """Liest eine JSON-Datei.

    Args:
        path (Path): Pfad der Datei.

    Returns:
        dict: Der Inhalt.

    Raises:
        ValueError: Wenn die Datei kein gültiges JSON ist.
    """
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except ValueError as error:
        raise ValueError(f'{path.name} ist kein gültiges JSON: {error}') from None


def override(root):
    """Liest die Anpassungen des Fachprojekts.

    Args:
        root (Path): Wurzelordner des Fachprojekts.

    Returns:
        dict: Inhalt von factory-models.json; leer, wenn es sie nicht gibt.

    Raises:
        ValueError: Wenn unbekannte Angaben darin stehen.
    """
    path = Path(root) / OVERRIDE
    if not path.is_file():
        return {}
    own = read(path)
    unknown = set(own) - {'providers', 'tasks', 'levels', 'models'}
    if unknown:  # ein Tippfehler darf nicht unbemerkt wirkungslos bleiben
        raise ValueError(f'{OVERRIDE}: unbekannte Angabe {", ".join(sorted(unknown))}.')
    return own


def load(root):
    """Lädt die Tabelle der Factory und legt die Anpassungen des Fachprojekts darüber.

    Args:
        root (Path): Wurzelordner des Fachprojekts.

    Returns:
        dict: Tabelle mit tasks, levels und models.

    Raises:
        ValueError: Wenn eine Anpassung eine unbekannte Aufgabe nennt.
    """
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
    """Ermittelt die KI einer Aufgabe: die eigens genannte, sonst die des Projekts.

    Args:
        root (Path): Wurzelordner des Fachprojekts.
        engine (str): KI, mit der das Projekt arbeitet.
        task (str): Aufgabe, zum Beispiel "analyse" oder "junior".
        table (dict | None): Bereits geladene Tabelle; None lädt sie.

    Returns:
        str: Name der KI.
    """
    return (table or load(root))['tasks'][task].get('provider', engine)


def choose(root, engine, task, table=None):
    """Wählt das Modell für eine Aufgabe.

    Args:
        root (Path): Wurzelordner des Fachprojekts.
        engine (str): KI, mit der das Projekt arbeitet.
        task (str): Aufgabe, zum Beispiel "analyse" oder "junior".
        table (dict | None): Bereits geladene Tabelle; None lädt sie.

    Returns:
        Choice: Die Auswahl.

    Raises:
        ValueError: Wenn Stufe, Modell oder Aufwand fehlen oder nicht freigegeben sind.
    """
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
    """Prüft die Tabelle vor dem ersten Lauf.

    Args:
        root (Path): Wurzelordner des Fachprojekts.
        engine (str): KI, mit der das Projekt arbeitet.
        project_engine (str): KI aus factory-source.json; ohne eigene Liste ist nur sie erlaubt.

    Returns:
        dict: Die geprüfte Tabelle.

    Raises:
        ValueError: Wenn ein Anbieter nicht erlaubt ist oder die Tabelle Lücken hat.
    """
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
    """Nennt alle KIs, die in diesem Projekt vorkommen.

    Args:
        root (Path): Wurzelordner des Fachprojekts.
        engine (str): KI, mit der das Projekt arbeitet.
        table (dict | None): Bereits geladene Tabelle; None lädt sie.

    Returns:
        list[str]: Namen, sortiert.
    """
    table = table or load(root)
    return sorted({provider(root, engine, task, table) for task in table['tasks']})


def review_due(today=None):
    """Erinnert daran, die Modelltabelle zu prüfen, wenn sie zu alt ist.

    Args:
        today (date | None): Stichtag; None nimmt heute.

    Returns:
        str: Der Hinweis oder ein leerer Text.
    """
    table = read(TABLE)
    reviewed = date.fromisoformat(table['reviewed'])
    if (today or date.today()) <= reviewed + timedelta(days=table['review_after_days']):
        return ''
    return (f'Die Modelltabelle wurde zuletzt am {reviewed:%d.%m.%Y} geprüft. Bitte Modelle, Preise und '
            'Verbrauch prüfen (label-automatisierung.md, „Modelltabelle pflegen“).')

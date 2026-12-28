"""Die eigenen Begriffe der Factory. Jeder Connector übersetzt seinen Tracker in diese Objekte.

Beispiel: Aus dem GitHub-Issue #42 mit den Labels ["RE-Analyse", "Kunde"] wird
Feature(ref=42, phase="RE-Analyse", labels=["Kunde"], version="2026-12-18T09:00:00Z", ...).

@dataclass(frozen=True) bedeutet: Ein Objekt lässt sich nach dem Anlegen nicht mehr ändern.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import re

from .common import PHASES

HUMAN, BOT, AUTOMATION = 'human', 'bot', 'automation'
# Eine Zeile, die mit einer Fragen-ID beginnt, beantwortet die Frage, egal wie der RE sie abtrennt:
# 'F1.1: ja', 'F1.1 - ja', 'F1.1 ja', auch als Listenpunkt oder fett ('- **F1.1** ja').
QUESTION_ID = re.compile(r'^[ \t>*_-]*(F\d+\.\d+)(?![\d.]*\d)', re.MULTILINE)


@dataclass(frozen=True)
class Actor:
    """Wer etwas geschrieben oder getan hat; is_self ist True für den eigenen Zugang."""
    id: str
    name: str
    kind: str          # human (Mensch), bot oder automation
    is_self: bool = False


@dataclass(frozen=True)
class Feature:
    """Ein Feature-Issue mit Phase, Labels und Stand."""
    ref: int           # Nummer im gebundenen Projekt, Repository oder Team
    url: str
    title: str
    body: str          # reiner Text, wird nie als Markdown ausgewertet
    phase: str | None  # höchstens eine aus PHASES
    labels: list = field(default_factory=list)  # alle übrigen Labels, bleiben unberührt
    version: str = ''  # wird nur auf Gleichheit verglichen, nie ausgewertet
    open: bool = True


@dataclass(frozen=True)
class Contribution:
    """Ein Kommentar im Dialog eines Features."""
    id: str
    author: Actor | None
    created_at: str
    body: str
    reply_to: str | None = None          # Kommentar, auf den geantwortet wird, falls die Quelle Threads hat
    question_ids: list = field(default_factory=list)  # aus dem Text gelesen, zum Beispiel ["F2.1"]


@dataclass(frozen=True)
class PhaseEvent:
    """Das Setzen eines Phasenlabels durch eine Person."""
    event_id: str      # bleibt gleich und schützt vor doppelten Starts
    feature: int
    phase: str
    actor: Actor
    at: str


def split_phase(names):
    """Trennt das RE-Phasenlabel von allen übrigen Labels.

    Beispiel: ["RE-Analyse", "Kunde"] ergibt ("RE-Analyse", ["Kunde"]).

    Args:
        names (list[str]): Alle Labels des Issues.

    Returns:
        tuple[str | None, list[str]]: Phase und übrige Labels. Die Phase ist None, wenn keine oder mehr
        als eine gesetzt ist.
    """
    phases = [n for n in names if n in PHASES]
    others = [n for n in names if n not in PHASES]
    return (phases[0] if len(phases) == 1 else None), others


def question_ids(text):
    """Sucht die Fragen-IDs am Zeilenanfang eines Textes.

    Args:
        text (str | None): Text des Kommentars.

    Returns:
        list[str]: Zum Beispiel ["F1.1", "F1.2"].
    """
    return QUESTION_ID.findall(text or '')


def as_dict(value):
    """Wandelt ein Modellobjekt oder eine Liste davon für die JSON-Ausgabe um.

    Args:
        value (object | list): Dataclass-Objekt oder Liste.

    Returns:
        dict | list: Dieselben Daten als einfache Dictionaries.
    """
    if isinstance(value, list):
        return [as_dict(v) for v in value]
    return asdict(value)

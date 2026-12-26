"""The Factory's own objects. Connectors translate their tracker into these, nothing else.

Example: a GitHub issue #42 with labels ["RE-Analyse", "Kunde"] becomes
Feature(ref=42, phase="RE-Analyse", labels=["Kunde"], version="2026-12-18T09:00:00Z", ...).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import re

from .common import PHASES

HUMAN, BOT, AUTOMATION = 'human', 'bot', 'automation'
# A line that starts with a question ID answers it, however the RE separates the answer:
# 'F1.1: ja', 'F1.1 - ja', 'F1.1 ja', also as a list item or in bold ('- **F1.1** ja').
QUESTION_ID = re.compile(r'^[ \t>*_-]*(F\d+\.\d+)(?![\d.]*\d)', re.MULTILINE)


@dataclass(frozen=True)
class Actor:
    id: str
    name: str
    kind: str          # human, bot or automation
    is_self: bool = False


@dataclass(frozen=True)
class Feature:
    ref: int           # number inside the bound project, repository or team
    url: str
    title: str
    body: str          # plain text, never interpreted as Markdown
    phase: str | None  # at most one of PHASES
    labels: list = field(default_factory=list)  # all other labels, kept untouched
    version: str = ''  # opaque; only compared for equality
    open: bool = True


@dataclass(frozen=True)
class Contribution:
    id: str
    author: Actor | None
    created_at: str
    body: str
    reply_to: str | None = None          # thread parent where the source has threads
    question_ids: list = field(default_factory=list)  # e.g. ["F2.1"] read from the text


@dataclass(frozen=True)
class PhaseEvent:
    event_id: str      # stable, protects against double starts
    feature: int
    phase: str
    actor: Actor
    at: str


def split_phase(names):
    """Separate the single RE phase from all other labels. More than one phase stays visible as None."""
    phases = [n for n in names if n in PHASES]
    others = [n for n in names if n not in PHASES]
    return (phases[0] if len(phases) == 1 else None), others


def question_ids(text):
    return QUESTION_ID.findall(text or '')


def as_dict(value):
    if isinstance(value, list):
        return [as_dict(v) for v in value]
    return asdict(value)

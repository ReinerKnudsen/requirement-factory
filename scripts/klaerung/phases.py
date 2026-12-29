"""Welches Phasenlabel der RE als Nächstes setzen darf (feature-vorgang.md, DEC-018).

Alle anderen Wechsel gehören den Workern.

    ohne Label             -> RE-Eingang                  Analyst beginnt
    RE-Analyse             -> RE-Umfang-bestaetigt        Requirements Designer beginnt
    RE-Umfang-zur-Sichtung -> RE-Umfang-bestaetigt        Requirements Designer beginnt
    RE-Design              -> RE-Ausarbeitung-bestaetigt  Ausarbeitung wird gemergt
    RE-UI-Design           -> RE-Ausarbeitung-bestaetigt  Prototyp wird gebaut oder der UI-Entwurf gemergt
"""
from __future__ import annotations

from factory_source.common import ACCEPTED, APPROVAL, ENTRY, PHASES, UI_DESIGN, AccessError

NEXT = {None: ENTRY, 'RE-Analyse': APPROVAL, 'RE-Umfang-zur-Sichtung': APPROVAL, 'RE-Design': ACCEPTED,
        UI_DESIGN: ACCEPTED}


def next_phase(phase):
    """Nennt den nächsten Schritt des RE.

    Args:
        phase (str | None): Aktuelle Phase; None bedeutet: noch kein Label.

    Returns:
        str | None: Das nächste Label oder None, wenn der RE nicht am Zug ist.
    """
    return NEXT.get(phase)


def checked_step(labels, target):
    """Lehnt jeden Labelwechsel ab, der nicht der nächste Schritt des RE ist.

    Args:
        labels (list[str]): Labels des Issues.
        target (str | None): Gewünschtes Label.

    Returns:
        str: Das erlaubte Label.

    Raises:
        AccessError: Wenn der Schritt nicht vorgesehen ist oder mehrere RE-Labels gesetzt sind.
    """
    phases = [name for name in labels if name in PHASES]
    if len(phases) > 1:
        raise AccessError(f'Das Issue trägt mehrere RE-Labels ({", ".join(phases)}). Bitte dort eines stehen lassen.')
    current = phases[0] if phases else None
    if target is None or next_phase(current) != target:
        raise AccessError(f'Nach {current or "keinem RE-Label"} kann hier nicht {target} gesetzt werden.')
    return target

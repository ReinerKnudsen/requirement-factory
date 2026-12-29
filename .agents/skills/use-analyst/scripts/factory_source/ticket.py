"""Aufbau der Issue-Beschreibung, für alle Quellen gleich.

Die Beschreibung hat zwei Teile. Das "Anliegen" schreiben Menschen frei; die Factory ersetzt
immer nur den Text zwischen den beiden Markierungen:

    Anliegen
    - Was soll erreicht werden, für wen, warum

    === RE-Entwurf (Factory) ===
    Ziel
    - ...
    === Ende RE-Entwurf ===
"""
from __future__ import annotations

from .common import AccessError

START = '=== RE-Entwurf (Factory) ==='
END = '=== Ende RE-Entwurf ==='


def draft_of(body):
    """Liefert den aktuellen Entwurf der Factory.

    Args:
        body (str | None): Vollständige Beschreibung des Issues.

    Returns:
        str | None: Text zwischen den Markierungen oder None, wenn es noch keinen Entwurf gibt.
    """
    body = body or ''
    if START not in body:
        return None
    start = body.index(START) + len(START)
    end = body.find(END, start)
    return body[start:end if end >= 0 else len(body)].strip('\n')


def request_of(body):
    """Liefert, was Menschen geschrieben haben: die Beschreibung ohne den Factory-Entwurf.

    Args:
        body (str | None): Vollständige Beschreibung des Issues.

    Returns:
        str: Das Anliegen.
    """
    head, _, rest = (body or '').partition(START)
    return (head.rstrip() + '\n' + rest.partition(END)[2].strip()).strip()


def merge_draft(body, draft):
    """Ersetzt in der Beschreibung nur den Factory-Abschnitt.

    Alles außerhalb der Markierungen bleibt Zeichen für Zeichen erhalten. Gibt es noch keinen
    Abschnitt, wird er unten angehängt.

    Args:
        body (str | None): Vollständige Beschreibung des Issues.
        draft (str): Neuer Entwurf ohne Markierungen.

    Returns:
        str: Die neue vollständige Beschreibung.

    Raises:
        AccessError: Wenn Markierungen fehlen, doppelt sind oder im Entwurf selbst vorkommen.
    """
    body, draft = body or '', draft.strip('\n')
    if START in draft or END in draft:
        raise AccessError('Der Entwurf darf die Abschnittsmarkierungen nicht selbst enthalten.')
    # Leerzeile vor der Endmarkierung: Quellen mit Markdown (Linear) würden sie sonst
    # in den letzten Listenpunkt hineinziehen.
    block = f'{START}\n{draft}\n\n{END}'
    if body.count(START) > 1 or body.count(END) > 1:
        raise AccessError('Mehrere Factory-Abschnitte in der Beschreibung; bitte von Hand bereinigen.')
    if START not in body:
        return (body.rstrip('\n') + '\n\n' if body.strip() else '') + block + '\n'
    head, rest = body.split(START, 1)
    if END not in rest:
        raise AccessError('Factory-Abschnitt ohne Endmarkierung; bitte von Hand bereinigen.')
    tail = rest.split(END, 1)[1]
    return head + block + tail

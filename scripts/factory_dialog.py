"""Wer spricht in den Kommentaren eines Feature-Issues mit wem?

Alle Worker schreiben als derselbe Bot. Deshalb nennt die erste Zeile eines Kommentars den
Sprecher, und kurze IDs verbinden eine Bitte mit ihrer Antwort: D1.1 für eine Rückfrage des
Requirements Designers, I1.1 für einen Hinweis des Integrators. Dieses Modul liest nur
Kommentare; es startet nichts.

Beispiel: Der Integrator schreibt

    Änderungshinweis des Integrators an den Requirements Designer
    I1.1: Die Rolle heißt seit #5 anders; bitte AK-2-01-03 angleichen.

Der Hinweis bleibt offen, bis ein späterer Kommentar eines Workers eine Zeile enthält, die mit
"I1.1:" beginnt.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

# Requirements Designer <-> Analyst, solange das Issue in RE-Design steht.
CONSULT_QUESTION='Rückfrage des Requirements Designers an den Analysten'
CONSULT_ANSWER='Antwort des Analysten an den Requirements Designer'
# Integrator -> Worker (es ist etwas zu tun) und Integrator -> alle (Feature wurde angesehen).
HINT_ANALYST='Änderungshinweis des Integrators an den Analysten'
HINT_DESIGNER='Änderungshinweis des Integrators an den Requirements Designer'
CHECK_NOTE='Prüfvermerk des Integrators'
# Kommentar des Analysten nach der Annahme durch den RE; beendet wie der Kommentar eines Menschen eine
# Kette von Bot-Runden.
ALIGNED='Konzeptabgleich nach der Annahme'
# Der unveränderte Bericht des Juniors nach der Annahme und was der Analyst daraus macht.
JUNIOR_REPORT='Bericht des Junior Engineers'
JUNIOR_REVIEWED='Auswertung des Junior-Berichts'
# Der UI-Designer legt einen Entwurf vor; der Dispatcher vermerkt, dass der RE ihn angenommen hat.
UI_REPORT='Bericht des UI-Designers'
UI_ACCEPTED='UI-Entwurf angenommen'
# So endet ein Kommentar des Dispatchers selbst; er ist keine Arbeit eines Workers.
DISPATCHER_NOTE='(Vom Dispatcher vermerkt.)'
# Zeile eines Workers, die andere betroffene Features nennt: "Betrifft auch: #2, #5".
REACH_LABEL='Betrifft auch:'

# Kommentare, die der RE nicht lesen muss. Braucht einer davon doch den RE, stellt er eine F-Frage.
BETWEEN_WORKERS=(CONSULT_QUESTION,CONSULT_ANSWER,HINT_ANALYST,HINT_DESIGNER,CHECK_NOTE,JUNIOR_REPORT)
# Unterhalb dieser Zeile richtet sich ein Kommentar nur noch an die anderen Worker; die Klärungs-UI klappt das ein.
WORKER_PART='Für die Assistenten'

# So viele Runden führen die Bots ohne Menschen; danach muss der RE entscheiden.
MAX_ROUNDS=3

HINTS={HINT_ANALYST:'Analyst',HINT_DESIGNER:'Requirements Designer'}
HINT_ID=re.compile(r'^[ \t>*_-]*(I\d+\.\d+)(?![\d.]*\d)',re.MULTILINE)
REACH=re.compile(r'^[ \t>*_-]*'+re.escape(REACH_LABEL)+r'(.*)$',re.MULTILINE)


@dataclass(frozen=True)
class Hint:
    """Ein offener Änderungshinweis des Integrators."""
    id: str           # "I1.1" oder leer, wenn der Integrator sie vergessen hat
    addressee: str    # Name der Rolle
    contribution: object
    stalled: bool     # oft genug versucht; ein Mensch muss es ansehen


def ordered(contributions):
    """Sortiert Kommentare nach ihrem Zeitpunkt.

    Args:
        contributions (list[Contribution]): Kommentare des Issues.

    Returns:
        list[Contribution]: Älteste zuerst.
    """
    return sorted(contributions,key=lambda c:c.created_at)


def marker(contribution):
    """Liest die erste nicht leere Zeile ohne Markdown-Zeichen; sie sagt, wer mit wem spricht.

    Args:
        contribution (Contribution): Ein Kommentar des Issues.

    Returns:
        str: Zum Beispiel "Prüfvermerk des Integrators".
    """
    line=next((line for line in contribution.body.splitlines() if line.strip()),'')
    return line.strip().strip('#*_ ')


def by_person(contribution):
    """Prüft, ob ein Mensch den Kommentar geschrieben hat.

    Args:
        contribution (Contribution): Ein Kommentar des Issues.

    Returns:
        bool: True für einen Menschen, der nicht der eigene Zugang ist.
    """
    author=contribution.author
    return bool(author and author.kind=='human' and not author.is_self)


def by_integrator(contribution):
    """Prüft, ob der Kommentar vom Integrator stammt.

    Args:
        contribution (Contribution): Ein Kommentar des Issues.

    Returns:
        bool: True, wenn der Bot ihn geschrieben hat und die erste Zeile zum Integrator gehört.
    """
    author=contribution.author
    return bool(author and author.is_self and marker(contribution) in (*HINTS,CHECK_NOTE))


def by_worker(contribution):
    """Prüft, ob der Kommentar vom Bot stammt, aber nicht vom Integrator.

    Args:
        contribution (Contribution): Ein Kommentar des Issues.

    Returns:
        bool: True zum Beispiel für Analyst, Requirements Designer und UI-Designer.
    """
    author=contribution.author
    return bool(author and author.is_self and not by_integrator(contribution))


def latest_of_worker(items):
    """Sucht den neuesten Kommentar eines Workers, ohne Vermerke von Integrator und Dispatcher.

    Args:
        items (list[Contribution]): Kommentare des Issues, älteste zuerst.

    Returns:
        Contribution | None: Der Kommentar oder None.
    """
    return next((c for c in reversed(items) if by_worker(c)
                 and (marker(c)==UI_ACCEPTED or not c.body.rstrip().endswith(DISPATCHER_NOTE))),None)


def since_person(items):
    """Liefert alles nach dem letzten Kommentar eines Menschen oder der letzten Annahme.

    Das ist eine ununterbrochene Kette von Bot-Runden; ihre Länge ist begrenzt (MAX_ROUNDS).

    Args:
        items (list[Contribution]): Kommentare des Issues, älteste zuerst.

    Returns:
        list[Contribution]: Die Kommentare dieser Kette.
    """
    last=max((i for i,c in enumerate(items) if by_person(c) or by_worker(c) and marker(c)==ALIGNED),default=-1)
    return items[last+1:]


def reach(contribution,own):
    """Liest, welche anderen Features ein Kommentar als betroffen nennt.

    Args:
        contribution (Contribution): Ein Kommentar des Issues.
        own (int): Nummer des eigenen Features; sie zählt nicht mit.

    Returns:
        set[int]: Nummern der betroffenen Features.
    """
    return {int(n) for line in REACH.findall(contribution.body) for n in re.findall(r'#(\d+)',line)}-{own}


def answered_ids(contribution):
    """Liest, welche Hinweise des Integrators ein Kommentar beantwortet.

    Args:
        contribution (Contribution): Ein Kommentar des Issues.

    Returns:
        set[str]: Zum Beispiel {"I1.1"}; leer, wenn kein Worker geschrieben hat.
    """
    return set(HINT_ID.findall(contribution.body)) if by_worker(contribution) else set()


def open_hints(items):
    """Sucht Hinweise des Integrators, die noch kein Worker beantwortet hat.

    Args:
        items (list[Contribution]): Kommentare des Issues, älteste zuerst.

    Returns:
        list[Hint]: Offene Hinweise, älteste zuerst.
    """
    chain=since_person(items)
    too_many=sum(marker(c) in HINTS for c in chain if by_integrator(c))>MAX_ROUNDS
    found=[]
    for i,c in enumerate(items):
        if not by_integrator(c) or marker(c) not in HINTS:continue
        later=[x for x in items[i+1:] if by_worker(x)]
        # Fragen zwischen den Workern und die Arbeit des UI-Designers sind keine gescheiterten Versuche.
        attempts=[x for x in later if marker(x) not in (CONSULT_QUESTION,CONSULT_ANSWER,UI_REPORT,UI_ACCEPTED)]
        done=set().union(*(answered_ids(x) for x in later))
        for hint in dict.fromkeys(HINT_ID.findall(c.body)) or ['']:
            if hint in done or not hint and later:continue
            found.append(Hint(hint,HINTS[marker(c)],c,too_many or len(attempts)>=MAX_ROUNDS))
    return found


def next_hint(items,roles=('Analyst','Requirements Designer')):
    """Wählt den Hinweis, der jetzt dran ist.

    Der Analyst kommt zuerst, weil der Requirements Designer auf dem Konzept aufbaut.

    Args:
        items (list[Contribution]): Kommentare des Issues, älteste zuerst.
        roles (tuple[str, ...]): Rollen, die infrage kommen, in ihrer Reihenfolge.

    Returns:
        Hint | None: Der Hinweis oder None.
    """
    hints=[h for h in open_hints(items) if not h.stalled]
    return next((h for role in roles for h in hints if h.addressee==role),None)

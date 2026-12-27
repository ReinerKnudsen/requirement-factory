"""Who speaks to whom in the comments of a feature issue.

All workers write as the same bot. The first line of a comment therefore names the speaker,
and short ids (D1.1 for a designer question, I1.1 for a hint of the Integrator) connect a
request with its answer. This module only reads comments; it starts nothing.

Example: the Integrator writes

    Änderungshinweis des Integrators an den Requirements Designer
    I1.1: Die Rolle heißt seit #5 anders; bitte AK-2-01-03 angleichen.

The hint stays open until a later comment of a worker has a line starting with "I1.1:".
"""
from __future__ import annotations

from dataclasses import dataclass
import re

# Requirements Designer <-> Analyst while the issue is in RE-Design.
CONSULT_QUESTION='Rückfrage des Requirements Designers an den Analysten'
CONSULT_ANSWER='Antwort des Analysten an den Requirements Designer'
# Integrator -> worker (work to do) and Integrator -> everybody (feature was looked at).
HINT_ANALYST='Änderungshinweis des Integrators an den Analysten'
HINT_DESIGNER='Änderungshinweis des Integrators an den Requirements Designer'
CHECK_NOTE='Prüfvermerk des Integrators'
# The Analyst's comment after the RE accepted the elaboration; like a human comment it ends a chain of bot rounds.
ALIGNED='Konzeptabgleich nach der Annahme'
# The Junior's unchanged report after the acceptance, and what the Analyst makes of it.
JUNIOR_REPORT='Bericht des Junior Engineers'
JUNIOR_REVIEWED='Auswertung des Junior-Berichts'
# The UI-Designer presents a draft; the dispatcher notes that the RE accepted it.
UI_REPORT='Bericht des UI-Designers'
UI_ACCEPTED='UI-Entwurf angenommen'
# How a comment of the dispatcher itself ends; it is no work of a worker.
DISPATCHER_NOTE='(Vom Dispatcher vermerkt.)'
# A line of a worker that names other features its work touches: "Betrifft auch: #2, #5".
REACH_LABEL='Betrifft auch:'

# Comments the RE does not have to read. If one of them needs the RE after all, it asks an F question.
BETWEEN_WORKERS=(CONSULT_QUESTION,CONSULT_ANSWER,HINT_ANALYST,HINT_DESIGNER,CHECK_NOTE,JUNIOR_REPORT)
# Below this line a comment to the RE goes on for the other workers only; the clarification UI folds it away.
WORKER_PART='Für die Assistenten'

# Rounds between bots without a person in between; afterwards the RE has to decide.
MAX_ROUNDS=3

HINTS={HINT_ANALYST:'Analyst',HINT_DESIGNER:'Requirements Designer'}
HINT_ID=re.compile(r'^[ \t>*_-]*(I\d+\.\d+)(?![\d.]*\d)',re.MULTILINE)
REACH=re.compile(r'^[ \t>*_-]*'+re.escape(REACH_LABEL)+r'(.*)$',re.MULTILINE)


@dataclass(frozen=True)
class Hint:
    id: str           # "I1.1", or empty if the Integrator forgot it
    addressee: str    # role name
    contribution: object
    stalled: bool     # tried often enough; a person has to look at it


def ordered(contributions):
    return sorted(contributions,key=lambda c:c.created_at)


def marker(contribution):
    """The first non-empty line without Markdown decoration: who speaks to whom in the bot dialog."""
    line=next((line for line in contribution.body.splitlines() if line.strip()),'')
    return line.strip().strip('#*_ ')


def by_person(contribution):
    author=contribution.author
    return bool(author and author.kind=='human' and not author.is_self)


def by_integrator(contribution):
    author=contribution.author
    return bool(author and author.is_self and marker(contribution) in (*HINTS,CHECK_NOTE))


def by_worker(contribution):
    """A comment of the Analyst or the Requirements Designer."""
    author=contribution.author
    return bool(author and author.is_self and not by_integrator(contribution))


def latest_of_worker(items):
    """The newest comment of a worker, without notes of the Integrator and the dispatcher; None if there is none."""
    return next((c for c in reversed(items) if by_worker(c)
                 and (marker(c)==UI_ACCEPTED or not c.body.rstrip().endswith(DISPATCHER_NOTE))),None)


def since_person(items):
    """Everything after the last human comment or the last acceptance: one uninterrupted chain of bot rounds."""
    last=max((i for i,c in enumerate(items) if by_person(c) or by_worker(c) and marker(c)==ALIGNED),default=-1)
    return items[last+1:]


def reach(contribution,own):
    """Numbers of the other features a comment names as affected."""
    return {int(n) for line in REACH.findall(contribution.body) for n in re.findall(r'#(\d+)',line)}-{own}


def answered_ids(contribution):
    return set(HINT_ID.findall(contribution.body)) if by_worker(contribution) else set()


def open_hints(items):
    """Hints of the Integrator that no worker has answered yet, oldest first."""
    chain=since_person(items)
    too_many=sum(marker(c) in HINTS for c in chain if by_integrator(c))>MAX_ROUNDS
    found=[]
    for i,c in enumerate(items):
        if not by_integrator(c) or marker(c) not in HINTS:continue
        later=[x for x in items[i+1:] if by_worker(x)]
        # Questions between the workers and the UI-Designer's work are no failed attempts at a hint.
        attempts=[x for x in later if marker(x) not in (CONSULT_QUESTION,CONSULT_ANSWER,UI_REPORT,UI_ACCEPTED)]
        done=set().union(*(answered_ids(x) for x in later))
        for hint in dict.fromkeys(HINT_ID.findall(c.body)) or ['']:
            if hint in done or not hint and later:continue
            found.append(Hint(hint,HINTS[marker(c)],c,too_many or len(attempts)>=MAX_ROUNDS))
    return found


def next_hint(items,roles=('Analyst','Requirements Designer')):
    """The hint to work on now. The Analyst goes first: the designer builds on the concept."""
    hints=[h for h in open_hints(items) if not h.stalled]
    return next((h for role in roles for h in hints if h.addressee==role),None)

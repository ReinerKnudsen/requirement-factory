"""Reads the clarification dialog of a feature: open questions, assumptions and their status.

Everything is derived from the contributions and the draft in the source; nothing is stored here.

Example:

    Analyst:  F1.1: Woran erkennt ihr eine Retoure?
              AN-03: Jede Retoure erhält eine Kennung.
    RE:       F1.1: An der Bestellnummer.
              AN-03: bestätigt

makes question F1.1 answered and assumption AN-03 "bestätigt". The answer to AN-03 alone would do as well:
whoever decides all assumptions of a question has answered the question.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re

from factory_dialog import BETWEEN_WORKERS, marker

OPEN, CONFIRMED, REJECTED, CHANGED, ANSWERED = 'offen', 'bestätigt', 'abgelehnt', 'geändert', 'beantwortet'
ADOPTED = 'mit Freigabe übernommen'

# After these phases the RE has approved the concept (DEC-018), so nothing older is open any more.
APPROVED_PHASES = {'RE-Umfang-bestaetigt', 'RE-Design', 'RE-Ausarbeitung-bestaetigt', 'RE-UI-Design', 'RE-QS'}
# The elaboration is accepted, also while the UI-Designer works.
FINISHED_PHASES = {'RE-Ausarbeitung-bestaetigt', 'RE-UI-Design', 'RE-QS'}

# "AN-12-03" is the third assumption of feature 12; "AN-03" is the older numbering across all features.
NUMBER = r'(\d{1,4}(?:-\d{1,3})?)'
ASSUMPTION_ID = re.compile(r'\bAN[- ]?' + NUMBER + r'\b')
LINE_START = r'^[ \t>*_-]*'
# "AN-13 (neu): Die FIN ..." at the start of a line introduces the assumption.
DEFINITION = re.compile(LINE_START + r'AN[- ]?' + NUMBER + r'\b\**[ \t]*(?:\([^)\n]*\))?\**[ \t]*:\**[ \t]*(\S.*)', re.MULTILINE)
# "AN-105: war bereits bestätigt, ..." reports the status of an assumption, it does not ask about it.
STATUS_REPORT = re.compile(r'(?:(?:ist|war|wurde|bleibt)\s+)?(?:(?:bereits|schon|weiterhin)\s+)?(?:bestätigt|geändert|abgelehnt|verworfen)\b')
# "F6.1: (ersetzt F5.1) ..." closes the older question.
REPLACED = re.compile(r'\bersetzt (F\d+\.\d+)\b')
QUESTION = re.compile(LINE_START + r'(F\d+\.\d+)\**[ \t]*(?:[:-]\**[ \t]*)?(.*)', re.MULTILINE)
# Place and quotation of a note (ui/notes.js) repeat the document, they are not the RE's words.
NOTE_SOURCE = re.compile(r'> „|Anmerkung zu ')
ONLY_SEPARATORS = re.compile(r'[\s,;/&+:-]*(?:und|sowie)?[\s,;/&+:-]*')


@dataclass
class Question:
    id: str
    contribution: str           # id of the contribution that asks it
    title: str                  # first line without the id
    assumptions: list = field(default_factory=list)  # ids introduced together with the question
    open: bool = True


@dataclass
class Assumption:
    id: str
    text: str
    contribution: str
    status: str = OPEN
    answer: str = ''            # what the RE last wrote about it


def assumption_id(number):
    *feature, count = map(int, number.split('-'))
    return '-'.join(['AN', *map(str, feature), f'{count:02d}'])


def is_assistant(contribution, assistants):
    author = contribution.author
    return bool(author) and author.id in assistants


def find_assistants(contributions):
    """Ids of the authors that act for the Factory.

    A machine account looks like a person on GitHub. What gives it away: it is the first one to
    mention a question id, because the RE only ever answers ids that were asked before.
    """
    assistants, seen = set(), set()
    for contribution in contributions:
        author = contribution.author
        if not author:
            continue
        new_ids = set(contribution.question_ids) - seen
        seen |= new_ids
        if author.kind != 'human' or (new_ids and not author.is_self):
            assistants.add(author.id)
    return assistants


def mentions(text):
    """Pairs (assumption id, what is said about it); 'AN-26, AN-27 bestätigt' counts for both."""
    result = []
    for line in (text or '').splitlines():
        if NOTE_SOURCE.match(line):
            continue
        found = list(ASSUMPTION_ID.finditer(line))
        waiting = []
        for index, match in enumerate(found):
            end = found[index + 1].start() if index + 1 < len(found) else len(line)
            said = line[match.end():end]
            waiting.append(assumption_id(match[1]))
            if index + 1 < len(found) and ONLY_SEPARATORS.fullmatch(said):
                continue
            result += [(name, said.strip(' \t:,;.-*')) for name in waiting]
            waiting = []
    return result


def status_of(said):
    """The decision in the RE's words; only the first sentence counts."""
    first = re.split(r'[.!?](?:\s|$)', said.lower(), maxsplit=1)[0]
    if re.search(r'\babgelehnt|\bnicht bestätigt|\bfalsch\b', first):
        return REJECTED
    if re.match(r'(?:ist |wird )?geändert\b', first):
        return CHANGED
    if re.search(r'\bbestätigt\b', first):
        return CONFIRMED
    return ANSWERED


def confirmed_in_draft(draft):
    """Ids the analyst marks as confirmed: '(bestätigt, AN-15, AN-24)'."""
    found = set()
    for bracket in re.findall(r'\(([^()]*)\)', draft or ''):
        if re.search(r'(?<!nicht )\bbestätigt\b', bracket):
            found |= {assumption_id(n) for n in ASSUMPTION_ID.findall(bracket)}
    return found


def definitions(text):
    """Matches of DEFINITION that state an assumption, without mere reports of its status."""
    return [m for m in DEFINITION.finditer(text) if not STATUS_REPORT.match(m[2])]


def find_questions(contributions, assistants, phase):
    questions, undecided = {}, {}  # undecided: assumptions introduced with a question and not mentioned since
    for contribution in contributions:
        if is_assistant(contribution, assistants):
            introduced = [assumption_id(m[1]) for m in definitions(contribution.body)]
            asked = [m for m in QUESTION.finditer(contribution.body) if m[1] not in questions]
            for match in asked:
                questions[match[1]] = Question(match[1], contribution.id, match[2].strip())
                for older in REPLACED.findall(match[2]):
                    if older in questions:
                        questions[older].open = False
            if asked:
                # Several questions in one contribution: each owns the assumptions up to the next one.
                for match in definitions(contribution.body):
                    owner = max((q for q in asked if q.start() < match.start()), key=lambda q: q.start(), default=asked[0])
                    questions[owner[1]].assumptions.append(assumption_id(match[1]))
                    undecided.setdefault(owner[1], set()).add(assumption_id(match[1]))
                if not introduced:
                    inline = dict.fromkeys(assumption_id(n) for n in ASSUMPTION_ID.findall(contribution.body))
                    if len(asked) == 1:
                        questions[asked[0][1]].assumptions = list(inline)
        else:
            for name in contribution.question_ids:
                if name in questions:
                    questions[name].open = False
            decided = {name for name, _ in mentions(contribution.body)}
            for name, waiting in undecided.items():
                waiting -= decided
                if not waiting:
                    questions[name].open = False
    if phase in APPROVED_PHASES:
        for question in questions.values():
            question.open = False
    return list(questions.values())


def find_assumptions(contributions, assistants, phase, draft):
    assumptions = {}
    raised_in_design = set()
    only_mentioned = set()  # never stated or asked here, e.g. the source of a change in another feature
    for contribution in contributions:
        if is_assistant(contribution, assistants):
            for match in definitions(contribution.body):
                name = assumption_id(match[1])
                only_mentioned.discard(name)
                known = assumptions.get(name)
                if known and known.status != OPEN and contribution.question_ids:
                    known.status = OPEN  # asked again in a new question
                if not known:
                    assumptions[name] = Assumption(name, match[2].strip(), contribution.id)
                elif contribution.question_ids:
                    known.text, known.contribution = match[2].strip(), contribution.id
                if not contribution.question_ids:
                    raised_in_design.add(name)
            for line in contribution.body.splitlines():
                for number in ASSUMPTION_ID.findall(line):
                    name = assumption_id(number)
                    if name not in assumptions and contribution.question_ids:
                        assumptions[name] = Assumption(name, QUESTION.sub(r'\2', line).strip(), contribution.id)
                        if not QUESTION.match(line):
                            only_mentioned.add(name)
        else:
            for name, said in mentions(contribution.body):
                if name in assumptions:
                    assumptions[name].status, assumptions[name].answer = status_of(said), said
    confirmed = confirmed_in_draft(draft)
    for name in only_mentioned - confirmed:
        if assumptions[name].status == OPEN:
            del assumptions[name]
    for name, assumption in assumptions.items():
        if name in confirmed and assumption.status in (OPEN, ANSWERED):
            assumption.status = CONFIRMED
        elif assumption.status == OPEN and (phase in FINISHED_PHASES
                                            or phase in APPROVED_PHASES and name not in raised_in_design):
            assumption.status = ADOPTED
    return sorted(assumptions.values(), key=lambda a: [int(n) for n in a.id[3:].split('-')])


def current_from(contributions, assistants, open_ids):
    """Index of the first contribution of the current round: after the last human one, or an open one."""
    last_human = max((i for i, c in enumerate(contributions) if not is_assistant(c, assistants)), default=-1)
    first = last_human + 1
    if first == len(contributions):
        first = max(last_human, 0)  # nothing new since: show what the person wrote last
    return min([first] + [i for i, c in enumerate(contributions) if c.id in open_ids])


def find_protocol(contributions, assistants, open_ids):
    """Ids of the contributions the RE can skip: talk among the assistants, and reports that a later one replaced.

    A report counts as replaced when the assistants worked on among themselves and then reported again,
    before the RE wrote anything. Whatever still waits for an answer always stays visible.
    """
    protocol, reports, since_talk = set(), [], False
    for contribution in contributions:
        if not is_assistant(contribution, assistants):
            reports, since_talk = [], False
        elif marker(contribution) in BETWEEN_WORKERS:
            protocol.add(contribution.id)
            since_talk = True
        else:
            if since_talk:
                protocol.update(reports)
                reports, since_talk = [], False
            reports.append(contribution.id)
    return protocol - open_ids


def read_dialog(contributions, phase, draft):
    """Everything the UI shows besides the raw texts."""
    contributions = sorted(contributions, key=lambda c: c.created_at)
    assistants = find_assistants(contributions)
    questions = find_questions(contributions, assistants, phase)
    assumptions = find_assumptions(contributions, assistants, phase, draft)
    open_ids = {q.contribution for q in questions if q.open} | {a.contribution for a in assumptions if a.status == OPEN}
    protocol = find_protocol(contributions, assistants, open_ids)
    return {
        'contributions': [{'id': c.id, 'author': c.author.name if c.author else '',
                           'assistant': is_assistant(c, assistants), 'created_at': c.created_at, 'body': c.body,
                           'protocol': c.id in protocol}
                          for c in contributions],
        'current_from': current_from(contributions, assistants, open_ids),
        'questions': [vars(q) for q in questions],
        'assumptions': [vars(a) for a in assumptions],
        'open': sum(q.open for q in questions) + sum(
            a.status == OPEN and not any(q.open and a.id in q.assumptions for q in questions) for a in assumptions),
        'waiting_for_assistant': bool(contributions) and not is_assistant(contributions[-1], assistants),
    }

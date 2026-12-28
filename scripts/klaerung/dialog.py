"""Liest aus den Kommentaren eines Features, welche Fragen und Annahmen es gibt und wie sie stehen.

Alles wird aus den Kommentaren und dem Entwurf in der Quelle abgeleitet; hier wird nichts gespeichert.

Beispiel:

    Analyst:  F1.1: Woran erkennt ihr eine Retoure?
              AN-03: Jede Retoure erhält eine Kennung.
    RE:       F1.1: An der Bestellnummer.
              AN-03: bestätigt

Danach ist Frage F1.1 beantwortet und Annahme AN-03 "bestätigt". Die Antwort zu AN-03 allein hätte
auch genügt: Wer alle Annahmen einer Frage entscheidet, hat die Frage beantwortet.

Einstieg ist read_dialog() am Ende der Datei. Die regulären Ausdrücke oben beschreiben, in welchen
Schreibweisen Fragen und Annahmen erkannt werden.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re

from factory_dialog import BETWEEN_WORKERS, marker

OPEN, CONFIRMED, REJECTED, CHANGED, ANSWERED = 'offen', 'bestätigt', 'abgelehnt', 'geändert', 'beantwortet'
ADOPTED = 'mit Freigabe übernommen'

# Nach diesen Phasen hat der RE das Konzept freigegeben (DEC-018); Älteres ist nicht mehr offen.
APPROVED_PHASES = {'RE-Umfang-bestaetigt', 'RE-Design', 'RE-Ausarbeitung-bestaetigt', 'RE-UI-Design', 'RE-QS'}
# Die Ausarbeitung ist angenommen, auch während der UI-Designer arbeitet.
FINISHED_PHASES = {'RE-Ausarbeitung-bestaetigt', 'RE-UI-Design', 'RE-QS'}

# "AN-12-03" ist die dritte Annahme von Feature 12; "AN-03" ist die ältere Zählung über alle Features.
NUMBER = r'(\d{1,4}(?:-\d{1,3})?)'
ASSUMPTION_ID = re.compile(r'\bAN[- ]?' + NUMBER + r'\b')
LINE_START = r'^[ \t>*_-]*'
# "AN-13 (neu): Die FIN ..." am Zeilenanfang führt eine Annahme ein.
DEFINITION = re.compile(LINE_START + r'AN[- ]?' + NUMBER + r'\b\**[ \t]*(?:\([^)\n]*\))?\**[ \t]*:\**[ \t]*(\S.*)', re.MULTILINE)
# "AN-105: war bereits bestätigt, ..." berichtet nur den Stand einer Annahme und fragt nicht danach.
STATUS_REPORT = re.compile(r'(?:(?:ist|war|wurde|bleibt)\s+)?(?:(?:bereits|schon|weiterhin)\s+)?(?:bestätigt|geändert|abgelehnt|verworfen)\b')
# "F6.1: (ersetzt F5.1) ..." schließt die ältere Frage.
REPLACED = re.compile(r'\bersetzt (F\d+\.\d+)\b')
QUESTION = re.compile(LINE_START + r'(F\d+\.\d+)\**[ \t]*(?:[:-]\**[ \t]*)?(.*)', re.MULTILINE)
# Stelle und Zitat einer Anmerkung (ui/notes.js) wiederholen das Dokument; es sind nicht die Worte des RE.
NOTE_SOURCE = re.compile(r'> „|Anmerkung zu ')
ONLY_SEPARATORS = re.compile(r'[\s,;/&+:-]*(?:und|sowie)?[\s,;/&+:-]*')


@dataclass
class Question:
    """Eine Frage des Assistenten."""
    id: str
    contribution: str           # Kennung des Beitrags, der sie stellt
    title: str                  # erste Zeile ohne die ID
    assumptions: list = field(default_factory=list)  # IDs, die zusammen mit der Frage eingeführt wurden
    open: bool = True


@dataclass
class Assumption:
    """Eine Annahme mit ihrem Stand."""
    id: str
    text: str
    contribution: str
    status: str = OPEN
    answer: str = ''            # was der RE zuletzt dazu geschrieben hat


def assumption_id(number):
    """Bringt die Nummer einer Annahme in eine einheitliche Form: "12-3" wird "AN-12-03".

    Args:
        number (str): Nummer, wie sie im Text steht.

    Returns:
        str: Die Kennung.
    """
    *feature, count = map(int, number.split('-'))
    return '-'.join(['AN', *map(str, feature), f'{count:02d}'])


def is_assistant(contribution, assistants):
    """Prüft, ob der Beitrag von der Factory stammt.

    Args:
        contribution (Contribution): Ein Kommentar des Issues.
        assistants (set[str]): Kennungen der Verfasser, die für die Factory schreiben.

    Returns:
        bool: True für einen Assistenten.
    """
    author = contribution.author
    return bool(author) and author.id in assistants


def find_assistants(contributions):
    """Ermittelt, welche Verfasser für die Factory schreiben.

    Ein Maschinenkonto sieht auf GitHub aus wie ein Mensch. Es verrät sich dadurch, dass es eine
    Fragen-ID als Erstes erwähnt; der RE antwortet immer nur auf IDs, die es schon gibt.

    Args:
        contributions (list[Contribution]): Kommentare des Issues.

    Returns:
        set[str]: Kennungen der Verfasser.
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
    """Sucht erwähnte Annahmen und was über sie gesagt wird; "AN-26, AN-27 bestätigt" gilt für beide.

    Args:
        text (str): Der zu verarbeitende Text.

    Returns:
        list[tuple[str, str]]: Kennung und zugehöriger Text.
    """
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
    """Leitet aus den Worten des RE die Entscheidung ab; es zählt nur der erste Satz.

    Args:
        said (str): Text hinter der Kennung.

    Returns:
        str: "bestätigt", "abgelehnt", "geändert" oder "beantwortet".
    """
    first = re.split(r'[.!?](?:\s|$)', said.lower(), maxsplit=1)[0]
    if re.search(r'\babgelehnt|\bnicht bestätigt|\bfalsch\b', first):
        return REJECTED
    if re.match(r'(?:ist |wird )?geändert\b', first):
        return CHANGED
    if re.search(r'\bbestätigt\b', first):
        return CONFIRMED
    return ANSWERED


def confirmed_in_draft(draft):
    """Sucht Annahmen, die der Analyst im Entwurf als bestätigt führt: "(bestätigt, AN-15, AN-24)".

    Args:
        draft (str): Aktueller Entwurf der Factory.

    Returns:
        set[str]: Kennungen.
    """
    found = set()
    for bracket in re.findall(r'\(([^()]*)\)', draft or ''):
        if re.search(r'(?<!nicht )\bbestätigt\b', bracket):
            found |= {assumption_id(n) for n in ASSUMPTION_ID.findall(bracket)}
    return found


def definitions(text):
    """Sucht Stellen, die eine Annahme aufstellen; bloße Berichte über ihren Stand zählen nicht.

    Args:
        text (str): Der zu verarbeitende Text.

    Returns:
        list[re.Match]: Fundstellen von DEFINITION.
    """
    return [m for m in DEFINITION.finditer(text) if not STATUS_REPORT.match(m[2])]


def find_questions(contributions, assistants, phase):
    """Sammelt alle Fragen und stellt fest, welche noch offen sind.

    Eine Frage ist erledigt, wenn ein Mensch sie mit ihrer ID beantwortet, alle zugehörigen Annahmen
    entscheidet, eine neuere Frage sie ersetzt oder das Konzept freigegeben ist.

    Args:
        contributions (list[Contribution]): Kommentare des Issues.
        assistants (set[str]): Kennungen der Verfasser, die für die Factory schreiben.
        phase (str | None): RE-Phase des Features.

    Returns:
        list[Question]: Fragen in der Reihenfolge, in der sie gestellt wurden.
    """
    questions, undecided = {}, {}  # undecided: mit einer Frage eingeführte Annahmen, die seitdem niemand erwähnt hat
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
                # Mehrere Fragen in einem Beitrag: Zu jeder gehören die Annahmen bis zur nächsten Frage.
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
    """Sammelt alle Annahmen mit ihrem aktuellen Stand.

    Die Kommentare werden der Reihe nach gelesen: Der Assistent stellt Annahmen auf, ein Mensch
    entscheidet sie. Danach zählen noch Bestätigungen im Entwurf und die Phase des Features.

    Args:
        contributions (list[Contribution]): Kommentare des Issues.
        assistants (set[str]): Kennungen der Verfasser, die für die Factory schreiben.
        phase (str | None): RE-Phase des Features.
        draft (str): Aktueller Entwurf der Factory.

    Returns:
        list[Assumption]: Annahmen, nach Nummer sortiert.
    """
    assumptions = {}
    raised_in_design = set()
    only_mentioned = set()  # hier nie aufgestellt oder erfragt, zum Beispiel als Quelle einer Änderung in einem anderen Feature
    for contribution in contributions:
        if is_assistant(contribution, assistants):
            for match in definitions(contribution.body):
                name = assumption_id(match[1])
                only_mentioned.discard(name)
                known = assumptions.get(name)
                if known and known.status != OPEN and contribution.question_ids:
                    known.status = OPEN  # in einer neuen Frage erneut gestellt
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
    """Findet den Beitrag, mit dem die aktuelle Runde beginnt.

    Das ist der erste nach dem letzten Beitrag eines Menschen oder ein früherer, der noch offen ist.

    Args:
        contributions (list[Contribution]): Kommentare des Issues.
        assistants (set[str]): Kennungen der Verfasser, die für die Factory schreiben.
        open_ids (set[str]): Beiträge, die noch auf eine Antwort warten.

    Returns:
        int: Position in der Liste.
    """
    last_human = max((i for i, c in enumerate(contributions) if not is_assistant(c, assistants)), default=-1)
    first = last_human + 1
    if first == len(contributions):
        first = max(last_human, 0)  # seitdem nichts Neues: zeigen, was der Mensch zuletzt geschrieben hat
    return min([first] + [i for i, c in enumerate(contributions) if c.id in open_ids])


def find_protocol(contributions, assistants, open_ids):
    """Sucht Beiträge, die der RE überspringen kann.

    Dazu gehören Gespräche der Assistenten untereinander und Berichte, die ein späterer ersetzt hat. Ein
    Bericht gilt als ersetzt, wenn die Assistenten danach unter sich weitergearbeitet und erneut
    berichtet haben, bevor der RE etwas schrieb. Was noch auf eine Antwort wartet, bleibt immer sichtbar.

    Args:
        contributions (list[Contribution]): Kommentare des Issues.
        assistants (set[str]): Kennungen der Verfasser, die für die Factory schreiben.
        open_ids (set[str]): Beiträge, die noch auf eine Antwort warten.

    Returns:
        set[str]: Kennungen der Beiträge.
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
    """Stellt alles zusammen, was die Klärungs-UI über den Dialog anzeigt.

    Args:
        contributions (list[Contribution]): Kommentare des Issues.
        phase (str | None): RE-Phase des Features.
        draft (str): Aktueller Entwurf der Factory.

    Returns:
        dict: Beiträge, Fragen, Annahmen, Zahl der offenen Punkte und ob ein Assistent am Zug ist.
    """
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

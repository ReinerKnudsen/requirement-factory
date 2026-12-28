"""Der Junior Engineer: liest ein angenommenes Feature ohne Vorwissen, als letzte KI-Prüfung.

Er bekommt die Beschreibung eines Features und die angenommenen PBIs als Text, sonst nichts:
keine Modelle, keinen Dialog, keine früheren Befunde, keine Werkzeuge (junior-review.md). Er läuft
nach der Annahme durch den RE (Entscheidung RE, 26.12.2026). Der Dispatcher veröffentlicht den
Bericht unverändert. Danach sortiert ihn der Analyst; nur eine fachliche Lücke wird zur Frage an den RE.

Beispiel für den Bericht. Die zweite Zeile sagt späteren Läufen, was schon geprüft ist:

    Bericht des Junior Engineers
    Geprüfter Stand: Main 0123456789abcdef0123456789abcdef01234567

    1. AK-2-01-03: ...
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess

import factory_dialog as dialog

ROLE='Junior Engineer'
FACTORY=Path(__file__).resolve().parents[1]
CHECKED=re.compile(r'^Geprüfter Stand: Main ([0-9a-f]{40})\s*$',re.MULTILINE)
NO_FINDINGS='Keine Befunde.'


def git(root,*args):
    """Führt einen Git-Befehl aus und bricht bei einem Fehler ab.

    Args:
        root (Path): Wurzelordner des Fachprojekts.
        *args (str): Git-Befehl mit Argumenten.

    Returns:
        str: Ausgabe des Befehls.

    Raises:
        CalledProcessError: Wenn Git einen Fehler meldet.
    """
    return subprocess.run(['git','-C',str(root),*args],check=True,capture_output=True,text=True).stdout


def is_pbi(iid,path):
    """Prüft am Dateinamen, ob eine Datei ein PBI dieses Features ist, zum Beispiel PBI-2-01-annehmen.md.

    Args:
        iid (int): Nummer des Feature-Issues.
        path (str): Pfad der Datei.

    Returns:
        bool: True für ein PBI des Features.
    """
    return re.fullmatch(rf'PBI-{iid}-\d[^/]*\.md',path.rsplit('/',1)[-1]) is not None


def pbis(root,commit,iid):
    """Liest die angenommenen PBIs eines Features aus Git.

    Args:
        root (Path): Wurzelordner des Fachprojekts.
        commit (str): Commit des Hauptbranches, der gelesen wird.
        iid (int): Nummer des Feature-Issues.

    Returns:
        list[tuple[str, str]]: Dateiname und Text, nach Nummer sortiert.
    """
    names=[n for n in git(root,'ls-tree','-r','-z','--name-only',commit).split('\0') if is_pbi(iid,n)]
    return [(name.rsplit('/',1)[-1],git(root,'show',f'{commit}:{name}')) for name in sorted(names)]


def last_checked(contributions):
    """Sucht den Commit, den der Junior zuletzt gelesen hat.

    Args:
        contributions (list[Contribution]): Kommentare des Issues.

    Returns:
        str | None: Commit aus dem neuesten Bericht; None, wenn es keinen gibt.
    """
    for contribution in reversed(dialog.ordered(contributions)):
        if dialog.by_worker(contribution) and dialog.marker(contribution)==dialog.JUNIOR_REPORT:
            found=CHECKED.search(contribution.body)
            return found and found[1]
    return None


def unreviewed(contributions):
    """Sucht einen Bericht mit Befunden, den der Analyst noch nicht ausgewertet hat.

    Das kommt zum Beispiel vor, wenn der Lauf des Analysten gescheitert ist.

    Args:
        contributions (list[Contribution]): Kommentare des Issues.

    Returns:
        Contribution | None: Der Bericht oder None.
    """
    for contribution in reversed(dialog.ordered(contributions)):
        if not dialog.by_worker(contribution):continue
        if dialog.marker(contribution)==dialog.JUNIOR_REVIEWED:return None
        if dialog.marker(contribution)==dialog.JUNIOR_REPORT:
            return contribution if has_findings(contribution.body.partition('\n\n')[2]) else None
    return None


def due(root,commit,iid,contributions):
    """Entscheidet, ob der Junior das Feature lesen soll.

    Normalerweise einmal je Feature; erneut nur nach einer neuen Freigabe oder wenn PBIs
    dazugekommen oder weggefallen sind.

    Args:
        root (Path): Wurzelordner des Fachprojekts.
        commit (str): Commit des Hauptbranches, der gelesen wird.
        iid (int): Nummer des Feature-Issues.
        contributions (list[Contribution]): Kommentare des Issues.

    Returns:
        bool: True, wenn ein Lauf fällig ist.
    """
    before=last_checked(contributions)
    if not before:return True
    try:changes=git(root,'diff','--name-status','--no-renames',before,commit).splitlines()
    except subprocess.CalledProcessError:return True  # unbekannter Commit, zum Beispiel nach neu geschriebener Historie
    for line in changes:
        status,path=line.split('\t',1)
        if status!='M' and (is_pbi(iid,path) or path.startswith(f'freigaben/feature-{iid}-')):return True
    return False


def prompt(description,files):
    """Baut den Auftrag aus Rolle, Aufgabe und genau dem erlaubten Material.

    Args:
        description (str): Beschreibung des Features.
        files (list[tuple[str, str]]): PBIs aus pbis().

    Returns:
        str: Der vollständige Prompt.
    """
    role=re.search(r'developer_instructions = """\n(.*?)"""',
                   (FACTORY/'.codex/agents/junior-engineer.toml').read_text(encoding='utf-8'),re.DOTALL)[1]
    task=(FACTORY/'templates/junior-reviewauftrag.md').read_text(encoding='utf-8').split('\n## Feature als Kontext')[0]
    material='\n\n'.join(text.strip() for _,text in files)
    return (f'{role}\n{task}\nHast du keine Erkenntnisse, antworte genau mit „{NO_FINDINGS}“\n\n'
            f'## Feature als Kontext\n\n{description.strip()}\n\n'
            f'## Zugehörige PBIs einschließlich Akzeptanzkriterien\n\n{material}\n')


def report_text(log):
    """Findet die endgültige Antwort in der Ausgabe von Claude oder Codex.

    Args:
        log (str): JSON-Zeilen der KI.

    Returns:
        str: Der Bericht; leer, wenn es keinen gibt.
    """
    answer=''
    for line in log.splitlines():
        try:event=json.loads(line)
        except ValueError:continue
        if not isinstance(event,dict):continue
        item=event.get('item') or {}
        if event.get('type')=='result':
            if event.get('is_error'):return ''
            answer=event.get('result') or ''
        elif event.get('type')=='item.completed' and item.get('type')=='agent_message':
            answer=item.get('text') or ''
    return answer.strip()


def comment(commit,report):
    """Baut den Kommentar, mit dem der Bericht veröffentlicht wird.

    Args:
        commit (str): Commit des Hauptbranches, der gelesen wird.
        report (str): Text des Berichts.

    Returns:
        str: Bericht mit Kopfzeile und geprüftem Commit.
    """
    return f'{dialog.JUNIOR_REPORT}\nGeprüfter Stand: Main {commit}\n\n{report}'


def has_findings(report):
    """Prüft, ob der Bericht Befunde enthält.

    Args:
        report (str): Text des Berichts.

    Returns:
        bool: False, wenn dort nur "Keine Befunde." steht.
    """
    return report.strip(' .*_')!=NO_FINDINGS.strip('.')

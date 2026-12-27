"""The Junior Engineer: a cold read of an accepted feature, the last AI check before it counts as defined.

It gets the description of one feature and its accepted PBIs as text, nothing else: no models, no
dialog, no earlier findings, no tools (junior-review.md). It runs after the RE accepted the
elaboration (decision RE, 26.12.2026). The dispatcher posts its report unchanged, then the Analyst
sorts it: only a business gap becomes a question to the RE.

Example of the report comment, from which a later acceptance reads what was already checked:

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
    return subprocess.run(['git','-C',str(root),*args],check=True,capture_output=True,text=True).stdout


def is_pbi(iid,path):
    return re.fullmatch(rf'PBI-{iid}-\d[^/]*\.md',path.rsplit('/',1)[-1]) is not None


def pbis(root,commit,iid):
    """[(file name, text)] of the accepted PBIs of this feature, in the order of their numbers."""
    names=[n for n in git(root,'ls-tree','-r','-z','--name-only',commit).split('\0') if is_pbi(iid,n)]
    return [(name.rsplit('/',1)[-1],git(root,'show',f'{commit}:{name}')) for name in sorted(names)]


def last_checked(contributions):
    """The commit of the newest report, or None if the Junior never read this feature."""
    for contribution in reversed(dialog.ordered(contributions)):
        if dialog.by_worker(contribution) and dialog.marker(contribution)==dialog.JUNIOR_REPORT:
            found=CHECKED.search(contribution.body)
            return found and found[1]
    return None


def unreviewed(contributions):
    """The newest report with findings that the Analyst has not sorted yet, for example after a failed run; else None."""
    for contribution in reversed(dialog.ordered(contributions)):
        if not dialog.by_worker(contribution):continue
        if dialog.marker(contribution)==dialog.JUNIOR_REVIEWED:return None
        if dialog.marker(contribution)==dialog.JUNIOR_REPORT:
            return contribution if has_findings(contribution.body.partition('\n\n')[2]) else None
    return None


def due(root,commit,iid,contributions):
    """Once per feature; again only after a new approval of the scope or a different set of PBIs."""
    before=last_checked(contributions)
    if not before:return True
    try:changes=git(root,'diff','--name-status','--no-renames',before,commit).splitlines()
    except subprocess.CalledProcessError:return True  # unknown commit, for example after a rewritten history
    for line in changes:
        status,path=line.split('\t',1)
        if status!='M' and (is_pbi(iid,path) or path.startswith(f'freigaben/feature-{iid}-')):return True
    return False


def prompt(description,files):
    """Role, assignment and exactly the allowed material."""
    role=re.search(r'developer_instructions = """\n(.*?)"""',
                   (FACTORY/'.codex/agents/junior-engineer.toml').read_text(encoding='utf-8'),re.DOTALL)[1]
    task=(FACTORY/'templates/junior-reviewauftrag.md').read_text(encoding='utf-8').split('\n## Feature als Kontext')[0]
    material='\n\n'.join(text.strip() for _,text in files)
    return (f'{role}\n{task}\nHast du keine Erkenntnisse, antworte genau mit „{NO_FINDINGS}“\n\n'
            f'## Feature als Kontext\n\n{description.strip()}\n\n'
            f'## Zugehörige PBIs einschließlich Akzeptanzkriterien\n\n{material}\n')


def report_text(log):
    """The final answer from the JSON lines of Claude or Codex; '' if there is none."""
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
    return f'{dialog.JUNIOR_REPORT}\nGeprüfter Stand: Main {commit}\n\n{report}'


def has_findings(report):
    return report.strip(' .*_')!=NO_FINDINGS.strip('.')

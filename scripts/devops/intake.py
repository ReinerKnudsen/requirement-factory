"""Creates the feature issue for a feature that was read from Azure DevOps."""
from __future__ import annotations

import re

from factory_source.common import AccessError
from factory_source.ticket import END, START

QUICK_ACTION = re.compile(r'^\s*/[a-z_]+\b.*$', re.M)


def origin(number):
    return f'Quelle: Azure DevOps, Feature {number}'


def take_over(source, number, title, text):
    """Create the issue under the RE's own name; returns it. No label: the RE starts the analysis."""
    title, text = ' '.join(title.split()), text.strip()
    if not title or not text:
        raise AccessError('Titel und Beschreibung dürfen nicht leer sein.')
    if START in text or END in text:
        raise AccessError('Der Text enthält die Abschnittsmarkierungen der Factory; bitte diese Zeilen entfernen.')
    action = QUICK_ACTION.search(text)
    if action:  # GitLab would run "/label ~RE-Eingang" instead of showing it
        raise AccessError(f'GitLab würde diese Zeile als Befehl ausführen: „{action[0].strip()}“. Bitte umformulieren.')
    for issue in source.open_issues():
        if origin(number) in (issue.get('description') or '').splitlines():
            raise AccessError(f'Feature {number} ist schon übernommen: {source.issue_url(issue["iid"])}')
    return source.create_issue(title, f'{text}\n\n{origin(number)}\n')

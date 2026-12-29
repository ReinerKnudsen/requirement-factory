"""Legt das Feature-Issue zu einem Feature an, das aus Azure DevOps gelesen wurde."""
from __future__ import annotations

import re

from factory_source.common import AccessError
from factory_source.ticket import END, START

QUICK_ACTION = re.compile(r'^\s*/[a-z_]+\b.*$', re.M)


def origin(number):
    """Bildet die Zeile, die die Herkunft festhält; an ihr erkennt take_over ein schon übernommenes Feature.

    Args:
        number (int): Nummer des Features in Azure DevOps.

    Returns:
        str: Die Herkunftszeile.
    """
    return f'Quelle: Azure DevOps, Feature {number}'


def take_over(source, number, title, text):
    """Legt das Issue unter dem Namen des RE an, ohne Label: Die Analyse startet der RE selbst.

    Args:
        source (Connector): Persönliche Verbindung des RE.
        number (int): Nummer des Features in Azure DevOps.
        title (str): Titel.
        text (str): Beschreibung als reiner Text.

    Returns:
        dict: Das neue Issue.

    Raises:
        AccessError: Wenn Angaben fehlen, der Text Befehle oder Markierungen enthält oder das Feature
            schon übernommen ist.
    """
    title, text = ' '.join(title.split()), text.strip()
    if not title or not text:
        raise AccessError('Titel und Beschreibung dürfen nicht leer sein.')
    if START in text or END in text:
        raise AccessError('Der Text enthält die Abschnittsmarkierungen der Factory; bitte diese Zeilen entfernen.')
    action = QUICK_ACTION.search(text)
    if action:  # GitLab würde "/label ~RE-Eingang" ausführen, statt es anzuzeigen
        raise AccessError(f'GitLab würde diese Zeile als Befehl ausführen: „{action[0].strip()}“. Bitte umformulieren.')
    for issue in source.open_issues():
        if origin(number) in (issue.get('description') or '').splitlines():
            raise AccessError(f'Feature {number} ist schon übernommen: {source.issue_url(issue["iid"])}')
    return source.create_issue(title, f'{text}\n\n{origin(number)}\n')

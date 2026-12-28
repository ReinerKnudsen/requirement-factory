"""Liest und schreibt factory-source.json: die Quelle, die ein Fachprojekt verwendet.

Die Datei legt initialize_project.py an. Beispiel für GitHub:

    {"version": 1, "connector": "github",
     "url": "https://github.com/acme/webshop",
     "credentials": {"file": ".env.analyst", "token": "GITHUB_ANALYST_TOKEN"},
     "engine": "claude"}

"engine" nennt die KI, mit der die Worker laufen (claude, codex oder mistral). Fehlt die Angabe,
gilt codex; das haben alle Projekte verwendet, bevor es die Auswahl gab.

In dieser Datei steht nie ein Geheimnis, nur der Name der Variablen in .env.analyst.
Sie ist JSON und nicht YAML, weil der Helfer mit der Standardbibliothek auskommen muss.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from .common import ENV_NAME, AccessError

CONFIG_NAME = 'factory-source.json'
DEFAULT_TOKENS = {'gitlab': 'GITLAB_ANALYST_TOKEN', 'github': 'GITHUB_ANALYST_TOKEN', 'linear': 'LINEAR_ANALYST_TOKEN'}
ENGINES = ('codex', 'claude', 'mistral')
DEFAULT_ENGINE = 'codex'


@dataclass(frozen=True)
class SourceConfig:
    """Der Inhalt von factory-source.json als Objekt; token ist nur der Variablenname."""
    connector: str
    url: str
    token: str
    repository: str | None = None   # Git-Remote; nötig, wenn die Quelle kein Git-Host ist (Linear)
    engine: str = DEFAULT_ENGINE    # KI, mit der die Worker dieses Projekts laufen

    def to_json(self):
        """Erzeugt den Text für factory-source.json.

        Returns:
            str: JSON mit Zeilenumbruch am Ende.
        """
        data = {'version': 1, 'connector': self.connector, 'url': self.url,
                'credentials': {'file': ENV_NAME, 'token': self.token}}
        if self.repository:
            data['repository'] = self.repository
        data['engine'] = self.engine
        return json.dumps(data, indent=2, ensure_ascii=False) + '\n'


def guess_connector(url):
    """Leitet die Art der Quelle aus der Adresse ab.

    Args:
        url (str): Webadresse der Quelle.

    Returns:
        str: "linear", "github" oder für alle anderen Server "gitlab".
    """
    host = (urlsplit(url).hostname or '').lower()
    if host == 'linear.app':
        return 'linear'
    if host == 'github.com':
        return 'github'
    return 'gitlab'


def checked_engine(engine):
    """Prüft den Namen der KI.

    Args:
        engine (str): KI, die arbeitet: "codex", "claude" oder "mistral".

    Returns:
        str: Der unveränderte Name.

    Raises:
        AccessError: Wenn die KI unbekannt ist.
    """
    if engine not in ENGINES:
        raise AccessError(f'{CONFIG_NAME}: engine ist {", ".join(ENGINES)}.')
    return engine


def build(url, connector=None, repository=None, engine=DEFAULT_ENGINE):
    """Baut eine neue Bindung aus den Angaben der Einrichtung.

    Args:
        url (str): Webadresse der Quelle.
        connector (str | None): Art der Quelle; None leitet sie aus der URL ab.
        repository (str | None): Git-URL des Fachprojekts; nur für Linear nötig.
        engine (str): KI, die arbeitet: "codex", "claude" oder "mistral".

    Returns:
        SourceConfig: Die geprüfte Bindung.

    Raises:
        AccessError: Wenn eine Angabe unbekannt ist oder fehlt.
    """
    connector = connector or guess_connector(url)
    if connector not in DEFAULT_TOKENS:
        raise AccessError(f'Unbekannte Quelle {connector}; erlaubt sind {", ".join(DEFAULT_TOKENS)}.')
    checked_engine(engine)
    if connector == 'linear' and not repository:
        raise AccessError('Für Linear die Git-URL des Fachprojekts als repository angeben.')
    return SourceConfig(connector, url.rstrip('/'), DEFAULT_TOKENS[connector], repository and repository.rstrip('/'), engine)


def parse(text):
    """Liest den Text von factory-source.json und prüft jede Angabe.

    Args:
        text (str): Inhalt der Datei.

    Returns:
        SourceConfig: Die geprüfte Bindung.

    Raises:
        AccessError: Wenn der Inhalt nicht zum erwarteten Aufbau passt.
    """
    try:
        data = json.loads(text)
    except ValueError:
        raise AccessError(f'{CONFIG_NAME} ist kein gültiges JSON.') from None
    if not isinstance(data, dict) or data.get('version') != 1:
        raise AccessError(f'{CONFIG_NAME}: version 1 erwartet.')
    connector, url = data.get('connector'), data.get('url')
    credentials = data.get('credentials') or {}
    if connector not in DEFAULT_TOKENS or not isinstance(url, str):
        raise AccessError(f'{CONFIG_NAME}: connector ({", ".join(DEFAULT_TOKENS)}) und url angeben.')
    if credentials.get('file', ENV_NAME) != ENV_NAME:
        raise AccessError(f'{CONFIG_NAME}: Zugangsdaten liegen ausschließlich in {ENV_NAME}.')
    token = credentials.get('token') or DEFAULT_TOKENS[connector]
    if not re.fullmatch(r'[A-Z][A-Z0-9_]{2,63}', token):
        raise AccessError(f'{CONFIG_NAME}: credentials.token ist ein Variablenname, kein Tokenwert.')
    repository = data.get('repository')
    if repository is not None and not isinstance(repository, str):
        raise AccessError(f'{CONFIG_NAME}: repository als URL angeben.')
    if connector == 'linear' and not repository:
        raise AccessError(f'{CONFIG_NAME}: Für Linear repository (Git-URL des Fachprojekts) angeben.')
    engine = checked_engine(data.get('engine', DEFAULT_ENGINE))
    return SourceConfig(connector, url.rstrip('/'), token, repository and repository.rstrip('/'), engine)


def load(root):
    """Lädt factory-source.json aus einem Fachprojekt.

    Args:
        root (Path): Wurzelordner des Fachprojekts.

    Returns:
        SourceConfig: Die geprüfte Bindung.

    Raises:
        AccessError: Wenn die Datei fehlt oder ungültig ist.
    """
    path = Path(root) / CONFIG_NAME
    if not path.is_file():
        raise AccessError(f'{CONFIG_NAME} fehlt im Fachprojekt; Factory-Initialisierung ausführen.')
    return parse(path.read_text(encoding='utf-8'))

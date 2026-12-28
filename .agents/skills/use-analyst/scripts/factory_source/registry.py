"""Findet zum Namen einer Quelle das passende Modul und stellt die Verbindung her.

Eine neue Quelle braucht nur ein neues Modul und eine Zeile in CONNECTORS.

Es gibt zwei Arten, sich zu verbinden:
"""
from __future__ import annotations

from importlib import import_module

from . import config as source_config
from .common import PERSONAL_ENV_NAME, AccessError, local_token

CONNECTORS = {'gitlab': 'gitlab', 'github': 'github', 'linear': 'linear'}


def module(name):
    """Lädt das Modul eines Connectors.

    Args:
        name (str): Name der Quelle, zum Beispiel "github".

    Returns:
        ModuleType: Das Python-Modul.
    """
    return import_module(f'{__package__}.{CONNECTORS[name]}')


def open_source(root, cfg=None, transport=None):
    """Verbindet sich als Projektbot.

    Liest factory-source.json (falls cfg fehlt) und den Token aus .env.analyst. Der Connector
    prüft beim Verbinden selbst, dass er zu genau diesem Projekt, Repository oder Team gehört.

    Args:
        root (Path): Wurzelordner des Fachprojekts.
        cfg (SourceConfig | None): Bindung des Projekts; None liest factory-source.json.
        transport (Callable | None): Ersatz für die Netzwerkschicht, zum Beispiel in Tests.

    Returns:
        tuple[SourceConfig, Connector]: Bindung und Verbindung.

    Raises:
        AccessError: Wenn Bindung, Token oder Identität nicht stimmen.
    """
    cfg = cfg or source_config.load(root)
    impl = module(cfg.connector)
    impl.project_location(cfg.url)
    connector_class = getattr(impl, 'Analyst')
    return cfg, connector_class(cfg.url, local_token(root, cfg.token), transport)


PERSONAL_TOKENS = {'gitlab': 'GITLAB_RE_TOKEN', 'github': 'GITHUB_RE_TOKEN'}


def connect_person(cfg, token, transport=None):
    """Verbindet sich als Person statt als Bot.

    Was die Klärungs-UI schreibt, trägt dadurch den Namen des RE.

    Args:
        cfg (SourceConfig): Bindung des Projekts.
        token (str): Persönlicher Token des RE.
        transport (Callable | None): Ersatz für die Netzwerkschicht, zum Beispiel in Tests.

    Returns:
        Connector: Die Verbindung.

    Raises:
        AccessError: Wenn die Quelle keinen persönlichen Zugang unterstützt.
    """
    connector_class = module(cfg.connector).Analyst
    if 'personal_access' not in connector_class.capabilities:
        raise AccessError(f'Persönlicher Zugang wird für {cfg.connector} noch nicht unterstützt.')
    return connector_class(cfg.url, token, transport, personal=True)


def open_source_as_person(root, cfg=None, transport=None):
    """Wie open_source, aber mit dem persönlichen Token des RE aus .env.re.

    Args:
        root (Path): Wurzelordner des Fachprojekts.
        cfg (SourceConfig | None): Bindung des Projekts; None liest factory-source.json.
        transport (Callable | None): Ersatz für die Netzwerkschicht, zum Beispiel in Tests.

    Returns:
        tuple[SourceConfig, Connector]: Bindung und Verbindung.

    Raises:
        AccessError: Wenn die Quelle keinen persönlichen Zugang unterstützt oder der Token fehlt.
    """
    cfg = cfg or source_config.load(root)
    if cfg.connector not in PERSONAL_TOKENS:
        raise AccessError(f'Persönlicher Zugang wird für {cfg.connector} noch nicht unterstützt.')
    return cfg, connect_person(cfg, local_token(root, PERSONAL_TOKENS[cfg.connector], PERSONAL_ENV_NAME), transport)

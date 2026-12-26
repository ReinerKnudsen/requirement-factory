"""Connector name -> module. A new source is one module plus one line here."""
from __future__ import annotations

from importlib import import_module

from . import config as source_config
from .common import PERSONAL_ENV_NAME, AccessError, local_token

CONNECTORS = {'gitlab': 'gitlab', 'github': 'github', 'linear': 'linear'}


def module(name):
    return import_module(f'{__package__}.{CONNECTORS[name]}')


def open_source(root, cfg=None, transport=None):
    """Read factory-source.json (unless given), the token from .env.analyst, and connect.

    Returns (config, connector). The connector has checked that it acts as a
    technical identity of exactly this project, repository or team.
    """
    cfg = cfg or source_config.load(root)
    impl = module(cfg.connector)
    impl.project_location(cfg.url)
    connector_class = getattr(impl, 'Analyst')
    return cfg, connector_class(cfg.url, local_token(root, cfg.token), transport)


PERSONAL_TOKENS = {'gitlab': 'GITLAB_RE_TOKEN', 'github': 'GITHUB_RE_TOKEN'}


def connect_person(cfg, token, transport=None):
    """Connect as a person, not as the Factory bot: what the clarification UI writes carries the RE's name."""
    connector_class = module(cfg.connector).Analyst
    if 'personal_access' not in connector_class.capabilities:
        raise AccessError(f'Persönlicher Zugang wird für {cfg.connector} noch nicht unterstützt.')
    return connector_class(cfg.url, token, transport, personal=True)


def open_source_as_person(root, cfg=None, transport=None):
    """Like open_source, but with the RE's personal token from .env.re."""
    cfg = cfg or source_config.load(root)
    if cfg.connector not in PERSONAL_TOKENS:
        raise AccessError(f'Persönlicher Zugang wird für {cfg.connector} noch nicht unterstützt.')
    return cfg, connect_person(cfg, local_token(root, PERSONAL_TOKENS[cfg.connector], PERSONAL_ENV_NAME), transport)

#!/usr/bin/env python3
"""Älterer Einstieg für GitLab; bleibt erhalten, damit fest gebundene Factory-Versionen weiterlaufen.

Dieses Skript enthält selbst keine Logik. Die Arbeit erledigt factory_source/gitlab.py.
Neue Aufrufe verwenden analyst_source.py; es liest die Quelle aus factory-source.json
im Fachprojekt, sodass niemand mehr eine URL angeben muss.

Beispiel:

    python3 analyst_gitlab.py --project-root . --project-url https://gitlab.example.org/team/shop show 12
"""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from factory_source import gitlab as _impl  # noqa: E402
from factory_source.cli import legacy_main  # noqa: E402
from factory_source.common import ENV_NAME, PHASES, AccessError  # noqa: E402,F401
from factory_source.common import local_token as _local_token  # noqa: E402

Analyst = _impl.Analyst
Transport = _impl.Transport
NoRedirect = _impl.NoRedirect
project_location = _impl.project_location
transport_args = _impl.transport_args
TOKEN_KEY = 'GITLAB_ANALYST_TOKEN'


def local_token(root, key=TOKEN_KEY):
    """Liest den Token des Bots aus .env.analyst.

    Args:
        root (Path): Wurzelordner des Fachprojekts.
        key (str): Name der Variablen in .env.analyst.

    Returns:
        str: Der Tokenwert.

    Raises:
        AccessError: Wenn die Datei fehlt, nicht geschützt ist oder keinen eindeutigen Wert enthält.
    """
    return _local_token(root, key)


class _Here:
    """Reicht die Namen dieses Skripts (Analyst, Transport, ...) an legacy_main weiter.

    Die Namen werden erst beim Zugriff nachgeschlagen. Dadurch können Tests zum Beispiel
    Transport durch eine Attrappe ersetzen, die nicht ins Netz geht.
    """

    def __getattr__(self, name):
        """Schlägt einen Namen in diesem Skript nach.

        Args:
            name (str): Gesuchter Name, zum Beispiel "Transport".

        Returns:
            object: Das, was in diesem Skript gerade unter dem Namen steht.
        """
        return globals()[name]


def main(argv=None):
    """Führt einen Befehl der Kommandozeile aus.

    Args:
        argv (list[str] | None): Argumente der Kommandozeile; None bedeutet: die echten aus sys.argv.

    Returns:
        int: Exitcode: 0 bei Erfolg, 2 bei einem Fehler.
    """
    return legacy_main(_Here(), argv, __doc__.splitlines()[0])


if __name__ == '__main__':
    sys.exit(main())

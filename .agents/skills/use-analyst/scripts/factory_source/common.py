"""Was alle Connectoren gemeinsam brauchen.

Dazu gehören die Phasenlabels der Factory, die Fehlerklassen, das Lesen des Tokens aus der
lokalen Datei, ein sicherer HTTP-Zugang und Prüfungen für Texte, Branch-Namen und Nummern.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
from urllib.request import HTTPRedirectHandler, build_opener

ENV_NAME = '.env.analyst'
# Persönlicher Zugang eines RE für die Klärungs-UI; ein Worker verwendet ihn nie.
PERSONAL_ENV_NAME = '.env.re'
ENTRY = 'RE-Eingang'
# Setzt ein Mensch auf ein vollständig geklärtes Feature: Auftrag an den Requirements Designer (DEC-018).
APPROVAL = 'RE-Umfang-bestaetigt'
# Setzt ein Mensch auf eine fertige Ausarbeitung: Sie wird gemergt und festgeschrieben (Entscheidung RE, 22.12.2026).
ACCEPTED = 'RE-Ausarbeitung-bestaetigt'
# Der UI-Designer arbeitet am angenommenen Feature (DEC-021); die Annahme seines Entwurfs führt zurück zu ACCEPTED.
UI_DESIGN = 'RE-UI-Design'
PHASES = ('RE-Eingang', 'RE-Analyse', 'RE-Umfang-zur-Sichtung', 'RE-Umfang-bestaetigt', 'RE-Design', ACCEPTED, UI_DESIGN, 'RE-QS')
# Farbe (hex, ohne '#') und Beschreibung für neu angelegte Phasenlabels; vorhandene Labels bleiben, wie sie sind.
PHASE_LABELS = {
    'RE-Eingang': ('6B7280', 'Featureidee aufgenommen'),
    'RE-Analyse': ('1D4ED8', 'Fachlichen Featureumfang gemeinsam klären'),
    'RE-Umfang-zur-Sichtung': ('D97706', 'Umfangsentwurf zur RE-Sichtung vorgelegt'),
    'RE-Umfang-bestaetigt': ('15803D', 'RE gibt das geklärte Feature zur Ausarbeitung frei'),
    'RE-Design': ('7C3AED', 'Requirements Designer arbeitet PBIs und AK aus'),
    ACCEPTED: ('0F766E', 'RE nimmt die Ausarbeitung an; sie wird gemergt und festgeschrieben'),
    UI_DESIGN: ('DB2777', 'UI-Designer entwirft die Oberfläche; Annahme mit ' + ACCEPTED),
    'RE-QS': ('0891B2', 'Konsistenzprüfung durch Integrator'),
}


# Phasen, die beim Freigeben am Issue stehen bleiben dürfen: Die Freigabe ersetzt sie. GitHub und
# GitLab erlauben mehrere Labels gleichzeitig, ein vergessenes altes Label soll nicht blockieren.
REPLACED_BY_APPROVAL = frozenset({'RE-Analyse', 'RE-Umfang-zur-Sichtung'})
REPLACED_BY_ACCEPTANCE = frozenset({'RE-Design', UI_DESIGN})


def sole_phase(labels, label):
    """Prüft, ob ein Label die einzige RE-Phase des Issues ist.

    Bei Freigabe und Annahme dürfen die Phasen davor noch stehen. Beispiel: Die Labels
    ["RE-Analyse", "RE-Umfang-bestaetigt"] gelten als freigegeben.

    Args:
        labels (Iterable[str]): Alle Labels des Issues.
        label (str): Gesuchte Phase.

    Returns:
        bool: True, wenn das Label gesetzt ist und keine andere Phase stört.
    """
    phases = set(labels) & set(PHASES)
    if label == APPROVAL:
        phases -= REPLACED_BY_APPROVAL
    if label == ACCEPTED:
        phases -= REPLACED_BY_ACCEPTANCE
    return label in labels and phases == {label}


class AccessError(Exception):
    """Eine Ablehnung, die man bedenkenlos anzeigen kann: ohne Token und ohne Rohantwort."""


class TokenRejected(AccessError):
    """Die Quelle nimmt den Token nicht (mehr) an, zum Beispiel weil er abgelaufen ist."""


def git_check(root, *args):
    """Führt einen Git-Befehl aus, ohne bei einem Fehler abzubrechen.

    Args:
        root (Path): Wurzelordner des Fachprojekts.
        *args (str): Git-Befehl mit Argumenten.

    Returns:
        CompletedProcess: Exitcode und Ausgabe; der Aufrufer entscheidet, was ein Fehler bedeutet.
    """
    return subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True)


def local_token(root, key, env_name=ENV_NAME):
    """Liest genau einen Wert aus der lokalen, von Git ignorierten Zugangsdatei.

    Vor dem Lesen wird geprüft, dass die Datei wirklich geheim ist: Sie ist kein Link, nicht
    versioniert, von Git ignoriert und nur für den eigenen Benutzer lesbar.

    Args:
        root (Path): Wurzelordner des Fachprojekts.
        key (str): Name der Variablen, zum Beispiel "GITHUB_ANALYST_TOKEN".
        env_name (str): Dateiname; .env.analyst für den Bot, .env.re für den RE.

    Returns:
        str: Der Tokenwert.

    Raises:
        AccessError: Wenn eine Prüfung scheitert oder der Wert fehlt oder mehrfach vorkommt.
    """
    root = Path(root).resolve()
    top = git_check(root, 'rev-parse', '--show-toplevel')
    if top.returncode or Path(top.stdout.strip()).resolve() != root:
        raise AccessError('Die Wurzel des Fachprojekt-Checkouts angeben.')
    secret = root / env_name
    if secret.is_symlink() or not secret.is_file():
        raise AccessError(f'Lokale reguläre {env_name} fehlt; keine Anmeldung wird ersatzweise verwendet.')
    if git_check(root, 'ls-files', '--error-unmatch', '--', env_name).returncode == 0:
        raise AccessError(f'{env_name} ist versioniert; Zugriff bis zur Klärung abgebrochen.')
    if git_check(root, 'check-ignore', '-q', '--', env_name).returncode != 0:
        raise AccessError(f'{env_name} wird nicht nachweislich von Git ignoriert.')
    if os.name == 'posix' and secret.stat().st_mode & 0o077:
        raise AccessError(f'Dateirechte begrenzen: chmod 600 {env_name}')
    if secret.stat().st_size > 65536:
        raise AccessError(f'Unerwartet große {env_name}; Inhalt lokal prüfen.')
    # Zeilen der Form KEY=wert suchen; auch "export KEY=wert" und Werte in Anführungszeichen gelten.
    values = []
    for line in secret.read_text(encoding='utf-8-sig').splitlines():
        match = re.fullmatch(r'\s*(?:export\s+)?' + re.escape(key) + r'\s*=\s*(.*?)\s*', line)
        if match:
            value = match[1]
            if value.startswith(('"', "'")):
                if len(value) < 2 or value[-1] != value[0]:
                    raise AccessError('Tokenwert hat unvollständige Anführungszeichen.')
                value = value[1:-1]
            values.append(value)
    if len(values) != 1 or not values[0] or any(c.isspace() for c in values[0]):
        raise AccessError(f'Genau einen nichtleeren {key} ohne Leerzeichen hinterlegen.')
    return values[0]


def no_redirect(source_name):
    """Baut eine Klasse, die jede HTTP-Weiterleitung ablehnt.

    So kann ein Token nie an einen anderen Server gelangen.

    Args:
        source_name (str): Name der Quelle für die Fehlermeldung.

    Returns:
        type: Die Handler-Klasse.
    """

    class NoRedirect(HTTPRedirectHandler):
        """Lehnt jede Weiterleitung ab."""

        def redirect_request(self, req, fp, code, msg, headers, newurl):
            """Wird von urllib bei einer Weiterleitung aufgerufen und bricht ab.

            Args:
                req (Request): Ursprüngliche Anfrage.
                fp (IO): Antwort des Servers.
                code (int): HTTP-Status.
                msg (str): Meldung zum Status.
                headers (Message): Kopfzeilen der Antwort.
                newurl (str): Ziel der Weiterleitung.

            Raises:
                AccessError: Immer.
            """
            raise AccessError(f'{source_name}-Weiterleitung abgelehnt; kanonische URL prüfen.')

    return NoRedirect


def opener(source_name):
    """Baut einen HTTP-Zugang, der keine Weiterleitungen befolgt.

    Args:
        source_name (str): Name der Quelle für Fehlermeldungen.

    Returns:
        OpenerDirector: Der HTTP-Zugang.
    """
    return build_opener(no_redirect(source_name)())


def guard_text(body, token):
    """Lässt nur Texte durch, die nicht leer sind und den Token nicht enthalten.

    Args:
        body (str): Text, der veröffentlicht werden soll.
        token (str): Zugangstoken der Quelle.

    Raises:
        AccessError: Wenn der Text leer ist oder den Token enthält.
    """
    if not body.strip() or (token and token in body):
        raise AccessError('Leerer Text oder Zugangsdaten im Beitrag; nichts veröffentlicht.')


BRANCH = re.compile(r'[A-Za-z0-9._][A-Za-z0-9._/-]{0,199}')


def branch_name(name):
    """Prüft, dass ein Name ein einfacher Branch-Name ist, keine Option und kein Pfadtrick.

    Args:
        name (str): Zu prüfender Name.

    Returns:
        str: Der unveränderte Name.

    Raises:
        AccessError: Wenn der Name nicht erlaubt ist.
    """
    if not isinstance(name, str) or not BRANCH.fullmatch(name) or '..' in name or name.endswith(('/', '.lock')):
        raise AccessError('Ungültiger Branch-Name.')
    return name


def positive(number, what='Issue-Nummer'):
    """Prüft, dass eine Nummer eine positive ganze Zahl ist.

    Args:
        number (int): Zu prüfende Nummer.
        what (str): Bezeichnung für die Fehlermeldung.

    Returns:
        int: Die unveränderte Nummer.

    Raises:
        AccessError: Wenn die Nummer nicht passt.
    """
    if not isinstance(number, int) or isinstance(number, bool) or number < 1:
        raise AccessError(f'Positive {what} angeben.')
    return number

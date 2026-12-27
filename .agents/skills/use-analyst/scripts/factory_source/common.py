"""Pieces every connector shares: errors, phases, local token file, safe HTTP opener."""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
from urllib.request import HTTPRedirectHandler, build_opener

ENV_NAME = '.env.analyst'
# Personal access of one RE for the clarification UI; never used by a worker.
PERSONAL_ENV_NAME = '.env.re'
ENTRY = 'RE-Eingang'
# Set by a person on a fully clarified feature: assignment for the Requirements Designer (DEC-018).
APPROVAL = 'RE-Umfang-bestaetigt'
# Set by a person on a finished elaboration: it is merged and fixed (decision RE, 22.12.2026).
ACCEPTED = 'RE-Ausarbeitung-bestaetigt'
# The UI-Designer works on the accepted feature (DEC-021); accepting his draft leads back to ACCEPTED.
UI_DESIGN = 'RE-UI-Design'
PHASES = ('RE-Eingang', 'RE-Analyse', 'RE-Umfang-zur-Sichtung', 'RE-Umfang-bestaetigt', 'RE-Design', ACCEPTED, UI_DESIGN, 'RE-QS')
# Colour (hex, no '#') and description for newly created phase labels; existing labels stay as they are.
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


# Phases a person may leave on the issue when approving it: the approval replaces them
# (on GitHub and GitLab labels are not exclusive, so a forgotten old label must not block).
REPLACED_BY_APPROVAL = frozenset({'RE-Analyse', 'RE-Umfang-zur-Sichtung'})
REPLACED_BY_ACCEPTANCE = frozenset({'RE-Design', UI_DESIGN})


def sole_phase(labels, label):
    """True if `label` is the issue's only RE phase; for the approval, older phases may remain."""
    phases = set(labels) & set(PHASES)
    if label == APPROVAL:
        phases -= REPLACED_BY_APPROVAL
    if label == ACCEPTED:
        phases -= REPLACED_BY_ACCEPTANCE
    return label in labels and phases == {label}


class AccessError(Exception):
    """A refusal that is safe to show: no token, no raw response body."""


class TokenRejected(AccessError):
    """The source does not accept the token (any more), for example because it has expired."""


def git_check(root, *args):
    return subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True)


def local_token(root, key, env_name=ENV_NAME):
    """Read exactly one value for `key` from the ignored, private env file of the checkout."""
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
    """A redirect handler that refuses every redirect, so a token never travels to another host."""
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            raise AccessError(f'{source_name}-Weiterleitung abgelehnt; kanonische URL prüfen.')
    return NoRedirect


def opener(source_name):
    return build_opener(no_redirect(source_name)())


def guard_text(body, token):
    """Refuse empty contributions and anything that contains the token."""
    if not body.strip() or (token and token in body):
        raise AccessError('Leerer Text oder Zugangsdaten im Beitrag; nichts veröffentlicht.')


BRANCH = re.compile(r'[A-Za-z0-9._][A-Za-z0-9._/-]{0,199}')


def branch_name(name):
    """A plain git branch name, never an option or a path trick."""
    if not isinstance(name, str) or not BRANCH.fullmatch(name) or '..' in name or name.endswith(('/', '.lock')):
        raise AccessError('Ungültiger Branch-Name.')
    return name


def positive(number, what='Issue-Nummer'):
    if not isinstance(number, int) or isinstance(number, bool) or number < 1:
        raise AccessError(f'Positive {what} angeben.')
    return number

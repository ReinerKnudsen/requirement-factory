"""Das Fachprojekt aus Sicht der Klärungs-UI, mit dem persönlichen Zugang des RE.

Die Klasse Workspace ist die Schaltstelle: Der Webserver (server.py) fragt nur sie. Sie holt
Issues aus der Quelle, PBIs aus Git (pbis.py) und wertet den Dialog aus (dialog.py).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import threading
from urllib.parse import urlencode, urlsplit

import factory_usage as usage
from factory_source import config as source_config
from factory_source.base import answered
from factory_source.common import APPROVAL, ENV_NAME, PERSONAL_ENV_NAME, PHASES, AccessError, TokenRejected, git_check, local_token
from factory_source.model import question_ids
from factory_source.registry import PERSONAL_TOKENS, connect_person, open_source_as_person
from factory_source.ticket import END, START, draft_of

from .dialog import read_dialog
from .pbis import PbiReader
from .phases import checked_step, next_phase

ACTIONS_WORKFLOW = '.github/workflows/re-analyst.yml'
REVIEW = 'RE-Umfang-zur-Sichtung'


class Outdated(AccessError):
    """Das Feature hat sich geändert, seit der RE es zuletzt gesehen hat."""


def token_page(cfg):
    """Bildet die Adresse, unter der man einen persönlichen Token anlegt, soweit möglich vorausgefüllt.

    Args:
        cfg (SourceConfig): Bindung des Projekts.

    Returns:
        str: Die URL.
    """
    url = urlsplit(cfg.url)
    if cfg.connector == 'github':
        owner = url.path.strip('/').split('/')[0]
        return 'https://github.com/settings/personal-access-tokens/new?' + urlencode(
            {'name': 'Klaerungs-UI', 'target_name': owner, 'expires_in': 90, 'issues': 'write'})
    return f'https://{url.netloc}/-/user_settings/personal_access_tokens?' + urlencode(
        {'name': 'Klaerungs-UI', 'scopes': 'api'})


def split_body(body):
    """Trennt die Beschreibung in das Anliegen der Menschen und den Entwurf der Factory.

    Args:
        body (str | None): Beschreibung des Issues.

    Returns:
        tuple[str, str]: Anliegen und Entwurf.
    """
    body = body or ''
    draft = draft_of(body)
    if draft is None:
        return body.strip(), ''
    head, rest = body.split(START, 1)
    tail = rest.split(END, 1)[1] if END in rest else ''
    return (head + tail).strip(), draft.strip()


def keep_out_of_git(root, name):
    """Lässt Git eine lokale Datei ignorieren, ohne dass dafür ein Commit nötig ist.

    Der Eintrag kommt in .git/info/exclude; diese Datei gilt nur auf diesem Rechner.

    Args:
        root (Path): Wurzelordner des Fachprojekts.
        name (str): Datei oder Ordner.

    Raises:
        AccessError: Wenn der Ordner kein Git-Checkout ist.
    """
    if git_check(root, 'check-ignore', '-q', '--', name).returncode == 0:
        return
    found = git_check(root, 'rev-parse', '--git-path', 'info/exclude')
    if found.returncode:
        raise AccessError('Der Ordner ist kein Git-Checkout.')
    exclude = root / found.stdout.strip()
    exclude.parent.mkdir(parents=True, exist_ok=True)
    text = exclude.read_text(encoding='utf-8') if exclude.exists() else ''
    exclude.write_text(text + ('' if not text or text.endswith('\n') else '\n') + name + '\n', encoding='utf-8')


class Workspace:
    """Das gebundene Fachprojekt und der Zugang des RE zu seiner Quelle."""

    def __init__(self, root, transport=None):
        """Lädt die Bindung und verbindet sich, falls schon ein persönlicher Token hinterlegt ist.

        Args:
            root (Path): Wurzelordner des Fachprojekts.
            transport (Callable | None): Ersatz für die Netzwerkschicht, zum Beispiel in Tests.

        Raises:
            AccessError: Wenn die Quelle nicht unterstützt wird oder der Zugang nicht nutzbar ist.
        """
        self.root = Path(root).resolve()
        self.config = source_config.load(self.root)
        if self.config.connector not in PERSONAL_TOKENS:
            raise AccessError(f'Die Klärungs-UI unterstützt {self.config.connector} noch nicht.')
        self.transport = transport
        self.pbi_reader = PbiReader(self.root)
        self.lock = threading.Lock()
        self.source = None
        self.dialogs = {}  # Issue-Nummer -> (Feature, Dialog); neu gelesen wird nur, wenn sich der Stand des Issues ändert
        self.token_rejected = False
        if (self.root / PERSONAL_ENV_NAME).exists():
            try:
                self.source = open_source_as_person(self.root, self.config, transport)[1]
            except TokenRejected:
                self.token_rejected = True  # die Seite fragt dann nach einem neuen

    # --- Zugang -----------------------------------------------------------
    def save_token(self, token):
        """Prüft den Token an der Quelle und speichert ihn nur in .env.re dieses Checkouts.

        Args:
            token (str): Persönlicher Token des RE.

        Raises:
            AccessError: Wenn der Token ungültig oder der des Bots ist.
        """
        token = token.strip()
        if not token or any(c.isspace() for c in token):
            raise AccessError('Bitte genau einen Token ohne Leerzeichen einfügen.')
        if token == self._bot_token():
            raise AccessError(f'Das ist der Token des Bots aus {ENV_NAME}. Hier gehört dein persönlicher Token hin.')
        source = connect_person(self.config, token, self.transport)
        keep_out_of_git(self.root, PERSONAL_ENV_NAME)
        path = self.root / PERSONAL_ENV_NAME
        if path.is_symlink():
            raise AccessError(f'{PERSONAL_ENV_NAME} ist ein Link; bitte entfernen.')
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as file:
            file.write(f'{PERSONAL_TOKENS[self.config.connector]}={token}\n')
        path.chmod(0o600)
        with self.lock:
            self.source, self.dialogs, self.token_rejected = source, {}, False

    def _bot_token(self):
        """Liest den Token des Bots, um eine Verwechslung zu erkennen.

        Returns:
            str | None: Der Token oder None.
        """
        try:
            return local_token(self.root, self.config.token)
        except AccessError:
            return None  # auf diesem Rechner gibt es keinen Bot-Zugang

    def connected(self):
        """Liefert die Verbindung des RE.

        Returns:
            Connector: Die Verbindung.

        Raises:
            AccessError: Wenn noch kein Zugang eingerichtet ist.
        """
        if self.source is None:
            raise AccessError('Noch kein persönlicher Zugang eingerichtet.')
        return self.source

    # --- Lesen ------------------------------------------------------------
    def overview(self):
        """Stellt die Startseite zusammen: Projekt, Zugang und alle offenen Features.

        Returns:
            dict: Daten für den Browser; ohne Zugang die Angaben, um ihn einzurichten.
        """
        try:
            issues = self.source.open_issues() if self.source else None
        except TokenRejected:
            self.source, self.token_rejected = None, True
        result = {'project': self.config.url, 'connector': self.config.connector, 'connected': self.source is not None}
        if self.source is None:
            return {**result, 'token_page': token_page(self.config), 'token_file': str(self.root / PERSONAL_ENV_NAME),
                    'token_rejected': self.token_rejected}
        features = [f for f in map(self.source.to_feature, issues) if f.phase]
        waiting = [self.source.to_feature(i) for i in issues if not set(i.get('labels') or []) & set(PHASES)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            dialogs = list(pool.map(self._dialog, features))
        entries = [{'ref': f.ref, 'title': f.title, 'phase': f.phase, 'version': f.version, 'open': d['open'],
                    'waiting_for_assistant': d['waiting_for_assistant']} for f, d in zip(features, dialogs)]
        workflow = self.root / ACTIONS_WORKFLOW
        text = workflow.read_text(encoding='utf-8') if workflow.is_file() else ''
        return {**result, 'starts_automatically': bool(text),
                'review_comment_starts': REVIEW in text,  # ältere Workflows übergehen Kommentare in dieser Phase
                'startable': [{'ref': f.ref, 'title': f.title, 'version': f.version} for f in sorted(waiting, key=lambda f: f.ref)],
                'features': sorted(entries, key=lambda e: e['ref'])}

    def _dialog(self, feature):
        """Wertet den Dialog eines Features aus und merkt sich das Ergebnis bis zur nächsten Änderung.

        Args:
            feature (Feature): Das Feature.

        Returns:
            dict: Ergebnis von read_dialog.
        """
        with self.lock:
            known = self.dialogs.get(feature.ref)
        if known and known[0].version == feature.version:
            return known[1]
        dialog = read_dialog(answered(self.connected().contributions(feature.ref)), feature.phase, split_body(feature.body)[1])
        with self.lock:
            self.dialogs[feature.ref] = (feature, dialog)
        return dialog

    def feature(self, ref):
        """Stellt alles zu einem Feature zusammen: Anliegen, Entwurf, Phase und Dialog.

        Args:
            ref (int): Nummer des Feature-Issues.

        Returns:
            dict: Daten für den Browser.
        """
        feature = self.connected().feature(ref)
        request, draft = split_body(feature.body)
        return {'ref': feature.ref, 'title': feature.title, 'url': feature.url, 'phase': feature.phase,
                'next_phase': next_phase(feature.phase) if feature.phase else None, 'version': feature.version, 'request': request, 'draft': draft, **self._dialog(feature)}

    def knowledge(self):
        """Sammelt alles, was der übergreifende Chat lesen darf.

        Returns:
            dict: Fachmodelle sowie je Feature Entwurf, Dialog und PBIs.
        """
        features = sorted(map(self.connected().to_feature, self.source.open_issues()), key=lambda f: f.ref)
        with ThreadPoolExecutor(max_workers=4) as pool:
            dialogs = list(pool.map(self._dialog, features))
        return {'models': self.pbi_reader.models(), 'features': [
            {'ref': f.ref, 'title': f.title, 'phase': f.phase, 'url': f.url, 'request': split_body(f.body)[0],
             'draft': split_body(f.body)[1], 'contributions': d['contributions'],
             'pbis': self.pbi_reader.read(f.ref, f.phase), 'models': self.pbi_reader.model_drafts(f.ref)}
            for f, d in zip(features, dialogs)]}

    def pbis(self, ref):
        """Liest die PBIs eines Features und den bisherigen Verbrauch.

        Args:
            ref (int): Nummer des Feature-Issues.

        Returns:
            dict: Dateien, Stand und Verbrauch.
        """
        found = self.pbi_reader.read(ref, self.connected().feature(ref).phase)  # holt alle Branches
        return {**found, 'usage': usage.total(usage.of_feature(usage.entries(self.root), ref))}

    def ui(self, ref):
        """Liest, welche Seiten der UI-Entwurf eines Features hat.

        Args:
            ref (int): Nummer des Feature-Issues.

        Returns:
            dict: Dateien und Stand.
        """
        return self.pbi_reader.ui(ref, self.connected().feature(ref).phase)

    def ui_page(self, ref, commit, name):
        """Liest eine Seite eines UI-Entwurfs.

        Args:
            ref (int): Nummer des Feature-Issues.
            commit (str): Commit, in dem sie liegt.
            name (str): Dateiname.

        Returns:
            str: HTML der Seite.
        """
        return self.pbi_reader.ui_page(ref, commit, name)

    def entries(self, ref):
        """Liefert die Bedeutung der Kennungen, die in den Texten des Features vorkommen.

        Args:
            ref (int): Nummer des Feature-Issues.

        Returns:
            dict: Kennung und Erklärung.
        """
        return self.pbi_reader.entries(ref, self.connected().feature(ref).phase)

    # --- Schreiben --------------------------------------------------------
    def answer(self, ref, text, last_seen):
        """Schreibt einen Kommentar als RE, außer es gibt einen Beitrag, den der RE noch nicht gesehen hat.

        Args:
            ref (int): Nummer des Feature-Issues.
            text (str): Text des Kommentars.
            last_seen (str | None): Kennung des letzten angezeigten Beitrags.

        Returns:
            dict: Fragen-IDs, die der Text beantwortet.

        Raises:
            Outdated: Wenn inzwischen etwas Neues da ist.
        """
        source = self.connected()
        contributions = source.contributions(ref)
        newest = max(contributions, key=lambda c: c.created_at, default=None)
        if (newest.id if newest else None) != last_seen:
            with self.lock:
                self.dialogs.pop(ref, None)
            raise Outdated('Inzwischen gibt es einen neuen Beitrag. Er wird jetzt angezeigt; dein Text ist noch da.')
        source.add_contribution(ref, text)
        with self.lock:
            self.dialogs.pop(ref, None)
        return {'question_ids': question_ids(text)}

    def set_phase(self, ref, target, version):
        """Setzt das nächste Phasenlabel des RE, aber nur auf dem Stand, den er gesehen hat.

        Args:
            ref (int): Nummer des Feature-Issues.
            target (str): Gewünschtes Label.
            version (str): Angezeigter Stand des Issues.

        Returns:
            dict: Leer; die Seite lädt danach neu.

        Raises:
            Outdated: Wenn sich das Issue geändert hat.
            AccessError: Wenn der Schritt nicht erlaubt ist oder noch Fragen offen sind.
        """
        source = self.connected()
        issue = source.show(ref)
        if issue.get('state') != 'opened':
            raise AccessError('Das Issue ist geschlossen.')
        checked_step(issue.get('labels') or [], target)
        if issue.get('updated_at') != version:
            raise Outdated('Das Feature hat sich inzwischen geändert. Der neue Stand wird jetzt angezeigt; das Label ist nicht gesetzt.')
        if target == APPROVAL and self._dialog(source.to_feature(issue))['open']:
            raise AccessError('Es sind noch Fragen oder Annahmen offen. Beantworte sie zuerst; die Freigabe bestätigt sie nicht mit.')
        source.set_phase(ref, target, version)
        with self.lock:
            self.dialogs.pop(ref, None)
        return {}

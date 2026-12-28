"""Connector für GitHub Issues: ein Repository, ein Maschinenkonto oder eine GitHub App.

GitHub-Kommentare haben keine Threads. Eine Antwort nennt deshalb die Frage, zu der sie gehört:
"F2.1: Ja, aber nur innerhalb von 14 Tagen." (siehe model.question_ids).

Aufbau: Transport schickt einzelne HTTP-Anfragen. GitHubConnector baut darauf die Methoden
aus base.Connector auf: Adressen, Lesen, Schreiben und die Suche nach neuen Aufträgen.
"""
from __future__ import annotations

from datetime import datetime
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request

from .base import Connector
from .common import ENTRY, sole_phase, PHASE_LABELS, PHASES, AccessError, TokenRejected, branch_name, guard_text, no_redirect, opener, positive
from .model import AUTOMATION, BOT, HUMAN, Actor

API = 'https://api.github.com'
NAME = re.compile(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})')
REPO = re.compile(r'[A-Za-z0-9._-]{1,100}')


def project_location(url):
    """Zerlegt eine Repository-URL; erlaubt ist nur https://github.com/<owner>/<repo>.

    Args:
        url (str): URL des Repositorys.

    Returns:
        tuple[str, str]: Eigentümer und Repository.

    Raises:
        AccessError: Wenn die URL anders aufgebaut ist.
    """
    parsed = urlsplit(url)
    if (parsed.scheme != 'https' or parsed.hostname != 'github.com' or parsed.port or parsed.username
            or parsed.password or parsed.query or parsed.fragment):
        raise AccessError('Eine Repository-URL der Form https://github.com/<owner>/<repo> angeben.')
    parts = parsed.path.strip('/').removesuffix('.git').split('/')
    if len(parts) != 2 or not NAME.fullmatch(parts[0]) or not REPO.fullmatch(parts[1]) or parts[1] in ('.', '..'):
        raise AccessError('Eine Repository-URL der Form https://github.com/<owner>/<repo> angeben.')
    return parts[0], parts[1]


NoRedirect = no_redirect('GitHub')


def transport_args(url, token):
    """Liefert die Argumente für Transport; jeder Connector braucht andere.

    Args:
        url (str): URL des Repositorys.
        token (str): Zugangstoken der Quelle.

    Returns:
        tuple: Bei GitHub nur der Token, denn die API-Adresse ist fest.
    """
    return (token,)


class Transport:
    """Schickt einzelne Anfragen an die GitHub-API."""

    def __init__(self, token):
        """Merkt sich den Token und bereitet den HTTP-Zugang vor.

        Args:
            token (str): Zugangstoken der Quelle.
        """
        self.token = token
        self.opener = opener('GitHub')

    def __call__(self, method, endpoint, payload=None):
        """Schickt eine Anfrage; dadurch lässt sich das Objekt wie eine Funktion aufrufen.

        Args:
            method (str): HTTP-Methode, zum Beispiel "GET".
            endpoint (str): Pfad hinter der API-Adresse.
            payload (dict | None): Daten, die als JSON mitgeschickt werden.

        Returns:
            dict | list: Die ausgewertete JSON-Antwort.

        Raises:
            TokenRejected: Wenn GitHub den Token ablehnt (HTTP 401).
            AccessError: Bei jedem anderen Fehler, ohne Rohantwort.
        """
        body = json.dumps(payload).encode() if payload is not None else None
        request = Request(API + '/' + endpoint, data=body, method=method,
                          headers={'Authorization': 'Bearer ' + self.token, 'Accept': 'application/vnd.github+json',
                                   'X-GitHub-Api-Version': '2022-11-28', 'Content-Type': 'application/json',
                                   'User-Agent': 'requirement-factory'})
        try:
            with self.opener.open(request, timeout=30) as response:
                raw = response.read()
                return json.loads(raw) if raw else {}
        except HTTPError as error:
            kind = TokenRejected if error.code == 401 else AccessError
            raise kind(f'GitHub-Zugriff fehlgeschlagen (HTTP {error.code} bei {method} {endpoint.split("?")[0]}); '
                       'Token, Rechte und Repository prüfen.') from None
        except (URLError, TimeoutError, ValueError, OSError):
            raise AccessError('GitHub-Antwort nicht erreichbar oder nicht auswertbar; TLS und Verbindung prüfen.') from None


class GitHubConnector(Connector):
    """Verbindung zu genau einem GitHub-Repository."""
    name = 'github'
    token_key = 'GITHUB_ANALYST_TOKEN'
    capabilities = frozenset({'push_events', 'personal_access'})

    def __init__(self, project_url, token, transport=None, personal=False):
        """Verbindet sich und prüft Repository und Identität.

        Args:
            project_url (str): URL des Repositorys.
            token (str): Zugangstoken der Quelle.
            transport (Callable | None): Ersatz für die Netzwerkschicht, zum Beispiel in Tests.
            personal (bool): True für den persönlichen Zugang des RE, False für den Bot.

        Raises:
            AccessError: Wenn Token, Repository oder Kontotyp nicht passen.
        """
        owner, repo = project_location(project_url)
        self.personal = personal  # eine Person schreibt unter ihrem eigenen Namen (Klärungs-UI)
        if token.startswith('ghp_') and not personal:
            raise AccessError('Klassischer Personal Access Token abgelehnt; Fine-grained Token eines Maschinenkontos '
                              'oder Installations-Token einer GitHub App verwenden.')
        self.token, self.owner, self.repo = token, owner, repo
        self.call = transport or Transport(token)
        repository = self.call('GET', f'repos/{owner}/{repo}')
        if not isinstance(repository, dict) or repository.get('full_name', '').lower() != f'{owner}/{repo}'.lower():
            raise AccessError('GitHub-Antwort passt nicht zum beauftragten Repository.')
        if not repository.get('has_issues', True):
            raise AccessError('Issues sind in diesem Repository abgeschaltet.')
        self.user = self._identity(token)
        if personal and self.user.get('type') != 'User':
            raise AccessError('Hier den Token deines persönlichen GitHub-Kontos verwenden, nicht den eines Bots.')
        self.prefix = f'repos/{owner}/{repo}/'
        # Dieselben Schlüssel liest der Dispatcher. Die id wird Teil eines Ordnernamens, deshalb ohne Schrägstrich.
        self.project = {'id': f'{owner}-{repo}', 'web_url': f'https://github.com/{owner}/{repo}',
                        'default_branch': repository.get('default_branch')}

    def _identity(self, token):
        """Ermittelt, wer hinter dem Token steht.

        Eine GitHub App (Token beginnt mit ghs_) handelt als <app>[bot] und kann nicht gefragt werden,
        wer sie ist. Ein Fine-grained Token handelt als sein Konto.

        Args:
            token (str): Zugangstoken der Quelle.

        Returns:
            dict: id, login und type des Kontos.

        Raises:
            AccessError: Wenn GitHub keine brauchbare Antwort gibt.
        """
        if token.startswith('ghs_'):
            return {'id': None, 'login': None, 'type': 'Bot', 'app_installation': True}
        user = self.call('GET', 'user')
        if not isinstance(user, dict) or not user.get('id'):
            raise AccessError('Unerwartete GitHub-Antwort bei der Identitätsprüfung.')
        return {'id': user['id'], 'login': user.get('login'), 'name': user.get('name'), 'type': user.get('type')}

    # --- Adressen ---------------------------------------------------------
    def issue_path(self, iid):
        """Bildet den API-Pfad eines Issues.

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            str: Der Pfad.
        """
        return self.prefix + f'issues/{positive(iid)}'

    def issue_url(self, iid):
        """Bildet die Webadresse eines Issues.

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            str: Die URL.
        """
        return self.project['web_url'] + f'/issues/{positive(iid)}'

    def same_issue(self, reference, iid):
        """Prüft, ob ein Verweis auf genau dieses Issue zeigt.

        Args:
            reference (str): Zu prüfende URL.
            iid (int): Nummer des Feature-Issues.

        Returns:
            bool: True, wenn beide dasselbe Issue meinen.
        """
        try:
            value = urlsplit(reference)
            return (value.scheme == 'https' and value.netloc.lower() == 'github.com'
                    and value.path.rstrip('/').lower() == f'/{self.owner}/{self.repo}/issues/{iid}'.lower())
        except (ValueError, TypeError):
            return False

    # --- Lesen ------------------------------------------------------------
    def check(self):
        """Nennt den angemeldeten Bot; das Verbinden selbst hat den Lesezugang schon geprüft.

        Returns:
            dict: Angaben zu Bot und Projekt. Schreiben wird nicht ausprobiert.
        """
        return {'bot': {k: self.user.get(k) for k in ('id', 'login', 'name', 'type')},
                'project_id': self.project['id'], 'read_access_verified': True, 'write_access_verified': False}

    def _raw_issue(self, iid):
        """Liest ein Issue so, wie GitHub es liefert.

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            dict: Das Issue.

        Raises:
            AccessError: Wenn die Nummer nicht passt oder zu einem Pull Request gehört.
        """
        issue = self.call('GET', self.issue_path(iid))
        if not isinstance(issue, dict) or issue.get('number') != iid:
            raise AccessError('Unerwartete Issue-Antwort.')
        if issue.get('pull_request'):
            raise AccessError('Nummer gehört zu einem Pull Request, nicht zu einem Issue.')
        return issue

    @staticmethod
    def _normalize(issue):
        """Bringt ein GitHub-Issue in die gemeinsame Form aller Connectoren.

        Args:
            issue (dict): Issue, wie GitHub es liefert.

        Returns:
            dict: iid, title, description, state (opened/closed), labels, updated_at und weitere Angaben.
        """
        return {'iid': issue['number'], 'title': issue.get('title'), 'description': issue.get('body') or '',
                'state': 'opened' if issue.get('state') == 'open' else 'closed', 'web_url': issue.get('html_url'),
                'labels': [label['name'] for label in issue.get('labels') or [] if isinstance(label, dict)],
                'assignees': [{'username': person.get('login')} for person in issue.get('assignees') or []],
                'user_notes_count': issue.get('comments'), 'updated_at': issue.get('updated_at')}

    def show(self, iid):
        """Liest ein Issue in der gemeinsamen Form.

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            dict: Das Issue.
        """
        return self._normalize(self._raw_issue(iid))

    def open_issues(self):
        """Liest alle offenen Issues. GitHub liefert dort auch Pull Requests; diese werden ausgelassen.

        Returns:
            list[dict]: Die Issues in der gemeinsamen Form.
        """
        return [self._normalize(issue) for issue in self.pages(self.prefix + 'issues?' + urlencode({'state': 'open'}))
                if not issue.get('pull_request')]

    def comments(self, iid, page=1):
        """Liest eine Seite Kommentare, so wie GitHub sie liefert.

        Args:
            iid (int): Nummer des Feature-Issues.
            page (int): Seitennummer ab 1.

        Returns:
            dict: Seitennummer, Kommentare und ob es weitere Seiten geben kann.

        Raises:
            AccessError: Wenn die Antwort keine Liste ist.
        """
        positive(page, 'Seitennummer')
        self._raw_issue(iid)
        notes = self.call('GET', self.issue_path(iid) + '/comments?' + urlencode({'page': page, 'per_page': 100}))
        if not isinstance(notes, list):
            raise AccessError('Unerwartete Kommentar-Antwort.')
        return {'page': page, 'may_have_more': len(notes) == 100, 'comments': notes}

    def pages(self, endpoint):
        """Liest eine Liste über alle Seiten hinweg.

        Args:
            endpoint (str): API-Pfad der Liste.

        Yields:
            dict: Ein Eintrag nach dem anderen.

        Raises:
            ValueError: Bei einer unerwarteten Antwort oder mehr als 100 Seiten.
        """
        for page in range(1, 101):
            data = self.call('GET', endpoint + ('&' if '?' in endpoint else '?') + urlencode({'per_page': 100, 'page': page}))
            if not isinstance(data, list):
                raise ValueError('Unerwartete GitHub-Listenantwort.')
            yield from data
            if len(data) < 100:
                return
        raise ValueError('Mehr als 100 Seiten; Auswahl vor weiterer Verarbeitung begrenzen.')

    def is_self(self, user):
        """Prüft, ob ein Benutzer der eigene Zugang ist.

        Args:
            user (dict | None): Benutzerangaben von GitHub.

        Returns:
            bool: True für das eigene Konto; bei einer App-Installation immer False.
        """
        user = user or {}
        if self.user.get('app_installation'):
            return False  # ein Installations-Token kann nicht fragen, wer er ist; seine Beiträge haben den Typ Bot
        return user.get('id') == self.user.get('id')

    def actor(self, user):
        """Übersetzt einen GitHub-Benutzer in einen Verfasser der Factory.

        Args:
            user (dict | None): Benutzerangaben von GitHub.

        Returns:
            Actor: Mensch oder Bot, mit Kennzeichen für den eigenen Zugang.
        """
        user = user or {}
        is_self = self.is_self(user)
        # Ein Maschinenkonto hat bei GitHub den Typ "User"; seine eigenen Beiträge gelten trotzdem als die des Bots.
        kind = BOT if user.get('type') == 'Bot' or (is_self and not self.personal) else HUMAN
        return Actor(id=str(user.get('id', '')), name=user.get('login') or '', kind=kind, is_self=is_self)

    def contributions(self, iid):
        """Liest alle Kommentare eines Issues.

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            list[Contribution]: Die Kommentare im Modell der Factory.
        """
        self._raw_issue(iid)
        return [self.contribution(c.get('id'), self.actor(c.get('user')), c.get('created_at'), c.get('body'))
                for c in self.pages(self.issue_path(iid) + '/comments')]

    # --- Schreiben --------------------------------------------------------
    def create_issue(self, title, body):
        """Legt ein Issue ohne Labels an und weist es der eigenen Person zu.

        Args:
            title (str): Titel.
            body (str): Beschreibung.

        Returns:
            dict: Das neue Issue in der gemeinsamen Form.
        """
        guard_text(title + body, self.token)
        return self._normalize(self.call('POST', self.prefix + 'issues',
                                         {'title': title, 'body': body, 'assignees': [self.user['login']]}))

    def write(self, iid, kind, body, expected=None):
        """Schreibt einen Kommentar oder ersetzt die Beschreibung.

        Args:
            iid (int): Nummer des Feature-Issues.
            kind (str): "comment" für einen Kommentar, sonst wird die Beschreibung ersetzt.
            body (str): Neuer Text.
            expected (str | None): Zuletzt gelesener Stand (updated_at) des Issues.

        Returns:
            dict: Antwort von GitHub.

        Raises:
            AccessError: Wenn der Text unzulässig ist oder das Issue inzwischen geändert wurde.
        """
        guard_text(body, self.token)
        current = self.show(iid)
        if kind == 'comment':
            return self.call('POST', self.issue_path(iid) + '/comments', {'body': body})
        if not expected or current.get('updated_at') != expected:
            raise AccessError('Issue wurde zwischenzeitlich geändert; neu lesen und Entwurf abgleichen.')
        # GitHub kann nicht "nur ändern, wenn unverändert"; die Sitzung muss die Schreiber abstimmen.
        return self._normalize(self.call('PATCH', self.issue_path(iid), {'body': body}))

    def phase(self, iid, name, expected):
        """Setzt ein Phasenlabel und entfernt die anderen Phasenlabels.

        Args:
            iid (int): Nummer des Feature-Issues.
            name (str): Neue Phase.
            expected (str | None): Zuletzt gelesener Stand (updated_at) des Issues.

        Returns:
            dict: Das Issue nach der Änderung.

        Raises:
            AccessError: Bei unbekannter Phase oder zwischenzeitlich geändertem Issue.
        """
        if name not in PHASES:
            raise AccessError('Unbekannte RE-Phase.')
        current = self.show(iid)
        if not expected or current.get('updated_at') != expected:
            raise AccessError('Issue wurde zwischenzeitlich geändert; Phase nach erneutem Lesen prüfen.')
        remove = [label for label in PHASES if label != name and label in current['labels']]
        if name in current['labels'] and not remove:
            return current
        return self.labels(iid, [name], remove)

    def labels(self, iid, add, remove):
        """Fügt Labels hinzu und entfernt Labels.

        Args:
            iid (int): Nummer des Feature-Issues.
            add (list[str]): Labels, die dazukommen.
            remove (list[str]): Labels, die wegfallen.

        Returns:
            dict: Das Issue nach der Änderung.

        Raises:
            AccessError: Wenn kein Label oder ein ungültiger Name angegeben ist.
        """
        names = list(add) + list(remove)
        if not names:
            raise AccessError('Mindestens ein hinzuzufügendes oder zu entfernendes Label angeben.')
        if any(not n.strip() or self.token in n for n in names):
            raise AccessError('Ungültiger Labelname.')
        path = self.issue_path(iid) + '/labels'
        if add:
            self.call('POST', path, {'labels': list(add)})
        for name in remove:
            self.call('DELETE', path + '/' + quote(name, safe=''))
        return self.show(iid)

    def change_request(self, branch, base, title, body):
        """Öffnet den Pull Request eines Branches als Entwurf oder findet den bereits offenen.

        Args:
            branch (str): Branch des Workers.
            base (str): Zielbranch, meist main.
            title (str): Titel.
            body (str): Beschreibung.

        Returns:
            str: URL des Pull Requests.
        """
        branch, base = branch_name(branch), branch_name(base)
        guard_text(title, self.token); guard_text(body, self.token)
        found = self.call('GET', self.prefix + 'pulls?' + urlencode({'head': f'{self.owner}:{branch}', 'base': base,
                                                                     'state': 'open'}))
        if isinstance(found, list) and found:
            return found[0]['html_url']
        payload = {'title': title, 'head': branch, 'base': base, 'body': body}
        try:
            created = self.call('POST', self.prefix + 'pulls', {**payload, 'draft': True})
        except AccessError:  # manche Tarife kennen in privaten Repositorys keine Entwürfe
            created = self.call('POST', self.prefix + 'pulls', payload)
        return created['html_url']

    def _leave_draft(self, request):
        """Beendet den Entwurfsstatus eines Pull Requests.

        Das kann nur die GraphQL-Schnittstelle von GitHub, nicht die REST-API. Ihre Fehler kommen
        mit HTTP 200 an, deshalb wird die Antwort hier eigens geprüft.

        Args:
            request (dict): Pull Request, wie GitHub ihn liefert.

        Raises:
            AccessError: Wenn der Status nicht geändert werden konnte.
        """
        answer = self.call('POST', 'graphql', {
            'query': 'mutation($id: ID!) { markPullRequestReadyForReview(input: {pullRequestId: $id}) '
                     '{ pullRequest { isDraft } } }',
            'variables': {'id': request['node_id']}})
        if answer.get('errors') or not answer.get('data'):
            raise AccessError('Pull Request ließ sich nicht aus dem Entwurf nehmen; Token-Rechte prüfen '
                              '(Pull requests und Contents: Read and write).')

    def merge_change_request(self, branch, base):
        """Mergt den offenen Pull Request eines Branches.

        Args:
            branch (str): Branch des Workers.
            base (str): Zielbranch, meist main.

        Returns:
            str: URL des gemergten Pull Requests.

        Raises:
            AccessError: Wenn es keinen offenen Pull Request gibt oder der Merge scheitert.
        """
        branch, base = branch_name(branch), branch_name(base)
        found = self.call('GET', self.prefix + 'pulls?' + urlencode({'head': f'{self.owner}:{branch}', 'base': base,
                                                                     'state': 'open'}))
        if not isinstance(found, list) or not found:
            raise AccessError('Kein offener Pull Request für diesen Branch.')
        if found[0].get('draft'):
            self._leave_draft(found[0])
        self.call('PUT', self.prefix + f'pulls/{positive(found[0]["number"], "PR-Nummer")}/merge', {'merge_method': 'merge'})
        return found[0]['html_url']

    def setup_labels(self):
        """Legt fehlende Phasenlabels an; vorhandene behalten Farbe und Text.

        Returns:
            dict: "created" und "existing" mit den Labelnamen.
        """
        existing = {label.get('name') for label in self.pages(self.prefix + 'labels')}
        created = []
        for name, (color, description) in PHASE_LABELS.items():
            if name not in existing:
                self.call('POST', self.prefix + 'labels', {'name': name, 'color': color, 'description': description})
                created.append(name)
        return {'created': created, 'existing': [n for n in PHASE_LABELS if n in existing]}

    # --- Unterstützung für den Dispatcher ----------------------------------
    def candidates(self, enabled_at, label=ENTRY):
        """Sucht offene Issues, bei denen ein Mensch das Startlabel zuletzt gesetzt hat.

        Das Label muss die einzige RE-Phase sein. RE-Eingang startet den Analysten,
        RE-Umfang-bestaetigt den Requirements Designer. Labels, die der Bot selbst gesetzt hat, zählen nicht.

        Args:
            enabled_at (str): Zeitpunkt (ISO); ältere Ereignisse zählen nicht.
            label (str): Gesuchtes Label.

        Yields:
            tuple[int, int]: Issue-Nummer und Kennung des Label-Ereignisses.
        """
        start = datetime.fromisoformat(enabled_at)
        for issue in self.pages(self.prefix + 'issues?' + urlencode({'state': 'open', 'labels': label})):
            if issue.get('pull_request'):
                continue
            current = self._normalize(issue)
            if not sole_phase(current['labels'], label):
                continue
            iid = current['iid']
            events = [e for e in self.pages(self.issue_path(iid) + '/events')
                      if e.get('event') in ('labeled', 'unlabeled') and (e.get('label') or {}).get('name') == label]
            if not events:
                continue
            # Nur das jüngste Ereignis zählt: Wurde das Label danach wieder entfernt, startet nichts.
            event = max(events, key=lambda e: (e.get('created_at') or '', e.get('id') or 0))
            actor = event.get('actor') or {}
            if (event.get('event') == 'labeled' and actor.get('type') == 'User' and not self.is_self(actor)
                    and datetime.fromisoformat(event['created_at'].replace('Z', '+00:00')) >= start):
                yield iid, event['id']


Analyst = GitHubConnector

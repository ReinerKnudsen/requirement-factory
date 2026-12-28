"""Connector für GitLab: ein Projekt, sein Projektbot, Issues mit Labels und Kommentaren.

Aufbau: Transport schickt einzelne HTTP-Anfragen. GitLabConnector baut darauf die Methoden
aus base.Connector auf: Adressen, Lesen, Schreiben und die Suche nach neuen Aufträgen.
"""
from __future__ import annotations

from datetime import datetime
import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request

from .base import Connector
from .common import ENTRY, sole_phase, PHASE_LABELS, PHASES, AccessError, TokenRejected, branch_name, guard_text, no_redirect, opener, positive
from .model import BOT, HUMAN, Actor

# GitLab merkt sich den Entwurfsstatus eines Merge Requests im Titel.
DRAFT = 'Draft: '
# detailed_merge_status: GitLab prüft einen Merge Request im Hintergrund, auch direkt nach dem Ende des Entwurfs.
STILL_CHECKING = {'unchecked', 'checking', 'preparing', 'approvals_syncing', 'draft_status', 'ci_still_running'}
MERGE_OBSTACLES = {
    'ci_still_running': 'Die Pipeline läuft noch.',
    'ci_must_pass': 'Die Pipeline muss zuerst erfolgreich sein.',
    'conflict': 'Es gibt einen Konflikt mit dem Hauptbranch.',
    'need_rebase': 'Der Branch muss zuerst auf den Hauptbranch aktualisiert werden (Rebase).',
    'not_approved': 'Das Projekt verlangt eine Freigabe (Approval) des Merge Requests durch eine Person.',
    'requested_changes': 'Eine Person hat im Merge Request Änderungen verlangt.',
    'discussions_not_resolved': 'Im Merge Request sind noch Diskussionen offen.',
    'status_checks_must_pass': 'Externe Prüfungen des Projekts müssen zuerst erfolgreich sein.',
}
MERGE_WAIT, MERGE_PAUSE = 300, 5  # Sekunden


def project_location(url):
    """Zerlegt eine Projekt-URL in Server und Projektpfad.

    Beispiel: https://gitlab.example.org/team/shop ergibt ("https://gitlab.example.org", "team/shop").

    Args:
        url (str): URL des Projekts.

    Returns:
        tuple[str, str]: Serveradresse und Projektpfad.

    Raises:
        AccessError: Wenn die URL Zugangsdaten enthält oder nicht auf ein Projekt zeigt.
    """
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise AccessError('Eine HTTPS-Projekt-URL ohne Zugangsdaten, Query oder Fragment angeben.')
    path = parsed.path.strip('/')
    if path.endswith('.git'):
        path = path[:-4]
    if len(path.split('/')) < 2 or any(p in ('', '.', '..', '-') for p in path.split('/')) or '%' in path:
        raise AccessError('Kanonische Projekt-URL mit Namespace und Projekt angeben.')
    return 'https://' + parsed.netloc, path


NoRedirect = no_redirect('GitLab')


def transport_args(url, token):
    """Liefert die Argumente für Transport; jeder Connector braucht andere.

    Args:
        url (str): URL des Projekts.
        token (str): Zugangstoken der Quelle.

    Returns:
        tuple[str, str]: Serveradresse und Token.
    """
    return project_location(url)[0], token


class Transport:
    """Schickt einzelne Anfragen an die GitLab-API."""

    def __init__(self, base, token):
        """Merkt sich Server und Token und bereitet den HTTP-Zugang vor.

        Args:
            base (str): Adresse des GitLab-Servers.
            token (str): Zugangstoken der Quelle.
        """
        self.base, self.token = base, token
        self.opener = opener('GitLab')

    def __call__(self, method, endpoint, payload=None):
        """Schickt eine Anfrage; dadurch lässt sich das Objekt wie eine Funktion aufrufen.

        Args:
            method (str): HTTP-Methode, zum Beispiel "GET".
            endpoint (str): Pfad hinter /api/v4/.
            payload (dict | None): Daten, die als JSON mitgeschickt werden.

        Returns:
            dict | list: Die ausgewertete JSON-Antwort.

        Raises:
            TokenRejected: Wenn GitLab den Token ablehnt (HTTP 401).
            AccessError: Bei jedem anderen Fehler, ohne Rohantwort.
        """
        body = json.dumps(payload).encode() if payload is not None else None
        request = Request(self.base + '/api/v4/' + endpoint, data=body, method=method,
                          headers={'PRIVATE-TOKEN': self.token, 'Accept': 'application/json',
                                   'Content-Type': 'application/json'})
        try:
            with self.opener.open(request, timeout=30) as response:
                return json.load(response)
        except HTTPError as error:
            kind = TokenRejected if error.code == 401 else AccessError
            raise kind(f'GitLab-Zugriff fehlgeschlagen (HTTP {error.code}); Token, Rolle und Ziel prüfen.') from None
        except (URLError, TimeoutError, ValueError, OSError):
            raise AccessError('GitLab-Antwort nicht erreichbar oder nicht auswertbar; TLS und Verbindung prüfen.') from None


class GitLabConnector(Connector):
    """Verbindung zu genau einem GitLab-Projekt."""
    name = 'gitlab'
    token_key = 'GITLAB_ANALYST_TOKEN'
    capabilities = frozenset({'threaded_replies', 'push_events', 'personal_access'})

    def __init__(self, project_url, token, transport=None, personal=False):
        """Verbindet sich und prüft Projekt und Identität.

        Ohne personal wird nur der Projektbot genau dieses Projekts akzeptiert.

        Args:
            project_url (str): URL des Projekts.
            token (str): Zugangstoken der Quelle.
            transport (Callable | None): Ersatz für die Netzwerkschicht, zum Beispiel in Tests.
            personal (bool): True für den persönlichen Zugang des RE, False für den Bot.

        Raises:
            AccessError: Wenn Projekt oder Konto nicht passen.
        """
        base, path = project_location(project_url)
        self.token = token
        self.call = transport or Transport(base, token)
        self.user = self.call('GET', 'user')
        self.project = self.call('GET', 'projects/' + quote(path, safe=''))
        if not isinstance(self.user, dict) or not isinstance(self.project, dict):
            raise AccessError('Unerwartete GitLab-Antwort bei der Identitätsprüfung.')
        project_id = self.project.get('id')
        if not isinstance(project_id, int) or self.project.get('path_with_namespace') != path:
            raise AccessError('GitLab-Antwort passt nicht zum beauftragten Projekt.')
        username = self.user.get('username', '')
        if personal:
            if self.user.get('bot'):
                raise AccessError('Hier deinen persönlichen GitLab-Token verwenden, nicht den eines Bots.')
        elif self.user.get('bot') is not True or not username.startswith(f'project_{project_id}_bot_'):
            raise AccessError('Zugang ist nicht der Projektbot dieses Fachprojekts; keine persönliche Anmeldung als Ersatz.')
        self.prefix = f'projects/{project_id}/'

    # --- Adressen ---------------------------------------------------------
    def issue_path(self, iid):
        """Bildet den API-Pfad eines Issues.

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            str: Der Pfad.
        """
        positive(iid)
        return self.prefix + f'issues/{iid}'

    def issue_url(self, iid):
        """Bildet die Webadresse eines Issues.

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            str: Die URL.
        """
        return self.project['web_url'] + f'/-/issues/{iid}'

    def same_issue(self, reference, iid):
        """Prüft, ob ein Verweis auf genau dieses Issue zeigt.

        GitLab kennt dafür zwei Schreibweisen: /-/issues/12 und /-/work_items/12.

        Args:
            reference (str): Zu prüfende URL.
            iid (int): Nummer des Feature-Issues.

        Returns:
            bool: True, wenn beide dasselbe Issue meinen.
        """
        try:
            value, project = urlsplit(reference), urlsplit(self.project['web_url'])
            prefix = project.path.rstrip('/')
            return (value.scheme == project.scheme and value.netloc.lower() == project.netloc.lower()
                    and value.path.rstrip('/') in {f'{prefix}/-/issues/{iid}', f'{prefix}/-/work_items/{iid}'})
        except (ValueError, TypeError, KeyError):
            return False

    # --- Lesen ------------------------------------------------------------
    def check(self):
        """Nennt den angemeldeten Bot; das Verbinden selbst hat den Lesezugang schon geprüft.

        Returns:
            dict: Angaben zu Bot und Projekt. Schreiben wird nicht ausprobiert.
        """
        return {'bot': {k: self.user.get(k) for k in ('id', 'username', 'name')},
                'project_id': self.project['id'], 'read_access_verified': True,
                'write_access_verified': False}

    def show(self, iid):
        """Liest ein Issue. Die Form von GitLab ist zugleich die gemeinsame Form aller Connectoren.

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            dict: Das Issue.

        Raises:
            AccessError: Bei einer unerwarteten Antwort.
        """
        issue = self.call('GET', self.issue_path(iid))
        if not isinstance(issue, dict):
            raise AccessError('Unerwartete Issue-Antwort.')
        return issue

    def open_issues(self):
        """Liest alle offenen Issues.

        Returns:
            list[dict]: Die Issues.
        """
        return list(self.pages(self.prefix + 'issues?' + urlencode({'state': 'opened'})))

    def comments(self, iid, page=1):
        """Liest eine Seite Kommentare, so wie GitLab sie liefert.

        Args:
            iid (int): Nummer des Feature-Issues.
            page (int): Seitennummer ab 1.

        Returns:
            dict: Seitennummer, Kommentare und ob es weitere Seiten geben kann.

        Raises:
            AccessError: Wenn die Antwort keine Liste ist.
        """
        positive(page, 'Seitennummer')
        notes = self.call('GET', self.issue_path(iid) + '/notes?' + urlencode({'page': page, 'per_page': 100, 'sort': 'asc'}))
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
                raise ValueError('Unerwartete GitLab-Listenantwort.')
            yield from data
            if len(data) < 100:
                return
        raise ValueError('Mehr als 100 Seiten; Auswahl vor weiterer Verarbeitung begrenzen.')

    def actor(self, user):
        """Übersetzt einen GitLab-Benutzer in einen Verfasser der Factory.

        Args:
            user (dict | None): Benutzerangaben von GitLab.

        Returns:
            Actor: Mensch oder Bot, mit Kennzeichen für den eigenen Zugang.
        """
        user = user or {}
        kind = BOT if user.get('bot') else HUMAN
        return Actor(id=str(user.get('id', '')), name=user.get('name') or user.get('username') or '',
                     kind=kind, is_self=user.get('id') == self.user.get('id'))

    def contributions(self, iid):
        """Liest alle Kommentare, nach Diskussionen gruppiert.

        Eine Antwort verweist auf den ersten Kommentar ihres Threads. Systemmeldungen fehlen.

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            list[Contribution]: Die Kommentare, älteste zuerst.
        """
        result = []
        for discussion in self.pages(self.issue_path(iid) + '/discussions'):
            notes = [n for n in discussion.get('notes') or [] if not n.get('system')]
            for index, note in enumerate(notes):
                result.append(self.contribution(note.get('id'), self.actor(note.get('author')), note.get('created_at'),
                                                note.get('body'), notes[0].get('id') if index else None))
        return sorted(result, key=lambda c: c.created_at)

    # --- Schreiben --------------------------------------------------------
    def create_issue(self, title, body):
        """Legt ein Issue ohne Labels an und weist es der eigenen Person zu.

        Args:
            title (str): Titel.
            body (str): Beschreibung.

        Returns:
            dict: Das neue Issue.
        """
        guard_text(title + body, self.token)
        return self.call('POST', self.prefix + 'issues',
                         {'title': title, 'description': body, 'assignee_ids': [self.user['id']]})

    def write(self, iid, kind, body, expected=None):
        """Schreibt einen Kommentar oder ersetzt die Beschreibung.

        Args:
            iid (int): Nummer des Feature-Issues.
            kind (str): "comment" für einen Kommentar, sonst wird die Beschreibung ersetzt.
            body (str): Neuer Text.
            expected (str | None): Zuletzt gelesener Stand (updated_at) des Issues.

        Returns:
            dict: Antwort von GitLab.

        Raises:
            AccessError: Wenn der Text unzulässig ist oder das Issue inzwischen geändert wurde.
        """
        guard_text(body, self.token)
        endpoint = self.issue_path(iid)
        if kind == 'comment':
            return self.call('POST', endpoint + '/notes', {'body': body})
        current = self.show(iid)
        if not expected or current.get('updated_at') != expected:
            raise AccessError('Issue wurde zwischenzeitlich geändert; neu lesen und Entwurf abgleichen.')
        # GitLab kann nicht "nur ändern, wenn unverändert"; die Sitzung muss die Schreiber abstimmen.
        return self.call('PUT', endpoint, {'description': body})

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
        labels = current.get('labels', [])
        remove = [label for label in PHASES if label != name and label in labels]
        if name in labels and not remove:
            return current
        return self.labels(iid, [name], remove)

    def labels(self, iid, add, remove):
        """Fügt Labels hinzu und entfernt Labels, beides in einer einzigen Anfrage.

        Args:
            iid (int): Nummer des Feature-Issues.
            add (list[str]): Labels, die dazukommen.
            remove (list[str]): Labels, die wegfallen.

        Returns:
            dict: Das Issue nach der Änderung.

        Raises:
            AccessError: Wenn kein Label oder ein ungültiger Name angegeben ist.
        """
        payload = {}
        for field, names in (('add_labels', add), ('remove_labels', remove)):
            if names:
                if any(not name.strip() or ',' in name or self.token in name for name in names):
                    raise AccessError('Ungültiger Labelname.')
                payload[field] = ','.join(names)
        if not payload:
            raise AccessError('Mindestens ein hinzuzufügendes oder zu entfernendes Label angeben.')
        return self.call('PUT', self.issue_path(iid), payload)

    def change_request(self, branch, base, title, body):
        """Öffnet den Merge Request eines Branches als Entwurf oder findet den bereits offenen.

        Args:
            branch (str): Branch des Workers.
            base (str): Zielbranch, meist main.
            title (str): Titel.
            body (str): Beschreibung.

        Returns:
            str: URL des Merge Requests.
        """
        branch, base = branch_name(branch), branch_name(base)
        guard_text(title, self.token); guard_text(body, self.token)
        found = self.call('GET', self.prefix + 'merge_requests?' + urlencode({'source_branch': branch, 'target_branch': base,
                                                                              'state': 'opened'}))
        if isinstance(found, list) and found:
            return found[0]['web_url']
        created = self.call('POST', self.prefix + 'merge_requests', {'source_branch': branch, 'target_branch': base,
                                                                     'title': DRAFT + title, 'description': body})
        return created['web_url']

    def merge_change_request(self, branch, base):
        """Mergt den offenen Merge Request eines Branches.

        Der Entwurfsstatus wird vorher beendet. Scheitert der Merge, wird er wiederhergestellt.

        Args:
            branch (str): Branch des Workers.
            base (str): Zielbranch, meist main.

        Returns:
            str: URL des gemergten Merge Requests.

        Raises:
            AccessError: Wenn es keinen offenen Merge Request gibt oder der Merge scheitert.
        """
        branch, base = branch_name(branch), branch_name(base)
        found = self.call('GET', self.prefix + 'merge_requests?' + urlencode({'source_branch': branch, 'target_branch': base,
                                                                              'state': 'opened'}))
        if not isinstance(found, list) or not found:
            raise AccessError('Kein offener Merge Request für diesen Branch.')
        path = self.prefix + f'merge_requests/{positive(found[0]["iid"], "MR-Nummer")}'
        title = found[0].get('title') or ''
        if title.startswith(DRAFT):
            self.call('PUT', path, {'title': title.removeprefix(DRAFT)})
        try:
            self._wait_until_mergeable(path)
            self.call('PUT', path + '/merge', {})
        except AccessError:  # weiter in Prüfung, damit ihn niemand versehentlich mergt
            if title.startswith(DRAFT):
                self.call('PUT', path, {'title': title})
            raise
        return found[0]['web_url']

    def _wait_until_mergeable(self, path):
        """Wartet, bis GitLab seine Hintergrundprüfung beendet hat.

        GitLab lehnt einen Merge ab, solange es noch prüft. Alle anderen Hindernisse kann nur ein
        Mensch beseitigen; sie werden deshalb in der Fehlermeldung benannt.

        Args:
            path (str): API-Pfad des Merge Requests.

        Raises:
            AccessError: Wenn ein Hindernis besteht oder die Wartezeit abläuft.
        """
        for remaining in range(MERGE_WAIT // MERGE_PAUSE, -1, -1):
            request = self.call('GET', path)
            status = request.get('detailed_merge_status') if isinstance(request, dict) else None
            if status in (None, 'mergeable'):  # None: GitLab vor 15.6; dann entscheidet der Merge-Aufruf selbst
                return
            if status not in STILL_CHECKING or not remaining:
                raise AccessError(MERGE_OBSTACLES.get(status, f'GitLab meldet den Merge Request als nicht mergebar ({status}).'))
            time.sleep(MERGE_PAUSE)

    def may_merge(self):
        """Prüft, ob dieses Konto in den Hauptbranch mergen darf.

        Returns:
            bool: True, wenn der Merge erlaubt ist.
        """
        branch = self.call('GET', self.prefix + 'repository/branches/' + quote(self.project['default_branch'], safe=''))
        # can_push gilt für alle, die hier pushen dürfen; developers_can_merge erlaubt den Merge der Rolle Developer.
        return bool(branch.get('can_push') or branch.get('developers_can_merge') or not branch.get('protected'))

    def missing_labels(self):
        """Nennt die Phasenlabels, die im Projekt noch fehlen.

        Returns:
            list[str]: Fehlende Labelnamen.
        """
        existing = {label.get('name') for label in self.pages(self.prefix + 'labels')}
        return [name for name in PHASE_LABELS if name not in existing]

    def setup_labels(self):
        """Legt fehlende Phasenlabels an; vorhandene behalten Farbe und Text.

        Returns:
            dict: "created" und "existing" mit den Labelnamen.
        """
        existing = {label.get('name') for label in self.pages(self.prefix + 'labels')}
        created = []
        for name, (color, description) in PHASE_LABELS.items():
            if name not in existing:
                self.call('POST', self.prefix + 'labels', {'name': name, 'color': '#' + color, 'description': description})
                created.append(name)
        return {'created': created, 'existing': [n for n in PHASE_LABELS if n in existing]}

    # --- Unterstützung für den Dispatcher ----------------------------------
    def candidates(self, enabled_at, label=ENTRY):
        """Sucht offene Issues, bei denen ein Mensch das Startlabel zuletzt gesetzt hat.

        Das Label muss die einzige RE-Phase sein. Labels, die ein Bot gesetzt hat, zählen nicht.

        Args:
            enabled_at (str): Zeitpunkt (ISO); ältere Ereignisse zählen nicht.
            label (str): Gesuchtes Label.

        Yields:
            tuple[int, int]: Issue-Nummer und Kennung des Label-Ereignisses.

        Raises:
            ValueError: Wenn GitLab ein Issue eines anderen Projekts liefert.
        """
        start = datetime.fromisoformat(enabled_at)
        for issue in self.pages(self.prefix + 'issues?' + urlencode({'state': 'opened', 'labels': label})):
            iid = issue.get('iid')
            if type(iid) is not int or issue.get('project_id') != self.project['id']:
                raise ValueError('Issue gehört nicht zum gebundenen Projekt.')
            if not sole_phase(issue.get('labels', []), label):
                continue
            events = [e for e in self.pages(self.issue_path(iid) + '/resource_label_events')
                      if (e.get('label') or {}).get('name') == label]
            if not events:
                continue
            # Nur das jüngste Ereignis zählt: Wurde das Label danach wieder entfernt, startet nichts.
            event = max(events, key=lambda e: e['id'])
            if (event.get('action') == 'add' and event.get('user', {}).get('id') != self.user['id']
                    and not (event.get('user') or {}).get('bot')
                    and datetime.fromisoformat(event['created_at'].replace('Z', '+00:00')) >= start):
                yield iid, event['id']


Analyst = GitLabConnector  # unter diesem Namen verwenden ihn der ältere Helfer und der Dispatcher

"""Connector für Linear: ein Team, ein OAuth-App-Zugang, Issues mit Labelgruppe und Kommentaren.

Linear hat keine REST-API, sondern GraphQL: Jede Anfrage ist ein Text, der genau die
gewünschten Felder nennt, und geht an dieselbe Adresse. Transport schickt sie ab,
LinearConnector baut darauf die Methoden aus base.Connector auf.
"""
from __future__ import annotations

from datetime import datetime
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request

from .base import Connector
from .common import ENTRY, sole_phase, PHASES, AccessError, guard_text, no_redirect, opener, positive
from .model import AUTOMATION, BOT, HUMAN, Actor

API_URL = 'https://api.linear.app/graphql'
CLOSED_STATES = ['completed', 'canceled', 'duplicate']


def project_location(url):
    """Zerlegt eine Team-URL; erlaubt ist nur https://linear.app/<workspace>/team/<KEY>.

    Args:
        url (str): URL des Linear-Teams.

    Returns:
        tuple[str, str]: Workspace und Teamkürzel.

    Raises:
        AccessError: Wenn die URL anders aufgebaut ist.
    """
    parsed = urlsplit(url)
    if (parsed.scheme != 'https' or parsed.hostname != 'linear.app' or parsed.port or parsed.username
            or parsed.password or parsed.query or parsed.fragment):
        raise AccessError('Eine Linear-Team-URL der Form https://linear.app/<workspace>/team/<KEY> angeben.')
    parts = parsed.path.strip('/').split('/')
    if len(parts) != 3 or parts[1] != 'team' or not re.fullmatch(r'[a-z0-9-]+', parts[0]) \
            or not re.fullmatch(r'[A-Z0-9]{1,10}', parts[2]):
        raise AccessError('Eine Linear-Team-URL der Form https://linear.app/<workspace>/team/<KEY> angeben.')
    return parts[0], parts[2]


NoRedirect = no_redirect('Linear')


def transport_args(url, token):
    """Liefert die Argumente für Transport; jeder Connector braucht andere.

    Args:
        url (str): URL des Linear-Teams.
        token (str): Zugangstoken der Quelle.

    Returns:
        tuple: Bei Linear nur der Token, denn die API-Adresse ist fest.
    """
    return (token,)


class Transport:
    """Schickt eine GraphQL-Anfrage und gibt deren Daten zurück, nie den Rohtext eines Fehlers."""

    def __init__(self, token):
        """Merkt sich den Token und bereitet den HTTP-Zugang vor.

        Args:
            token (str): Zugangstoken der Quelle.
        """
        self.token = token
        self.opener = opener('Linear')

    def __call__(self, query, variables=None):
        """Schickt eine Anfrage; dadurch lässt sich das Objekt wie eine Funktion aufrufen.

        Args:
            query (str): GraphQL-Text.
            variables (dict | None): Werte für die Platzhalter im GraphQL-Text.

        Returns:
            dict: Der Inhalt von "data" in der Antwort.

        Raises:
            AccessError: Bei jedem Fehler, ohne Rohantwort.
        """
        body = json.dumps({'query': query, 'variables': variables or {}}).encode()
        request = Request(API_URL, data=body, method='POST',
                          headers={'Authorization': 'Bearer ' + self.token,
                                   'Content-Type': 'application/json', 'Accept': 'application/json'})
        try:
            with self.opener.open(request, timeout=30) as response:
                answer = json.load(response)
        except HTTPError as error:
            raise AccessError(f'Linear-Zugriff fehlgeschlagen (HTTP {error.code}); Token, Rechte und Team prüfen.') from None
        except (URLError, TimeoutError, ValueError, OSError):
            raise AccessError('Linear-Antwort nicht erreichbar oder nicht auswertbar; TLS und Verbindung prüfen.') from None
        if not isinstance(answer, dict) or answer.get('errors') or not isinstance(answer.get('data'), dict):
            raise AccessError('Linear hat die Anfrage abgelehnt; Rechte, Team und Issue prüfen.')
        return answer['data']


ISSUE_FIELDS = '''id identifier number title description url createdAt updatedAt creator { id app }
  completedAt canceledAt archivedAt team { key } labels(first: 100) { nodes { id name } }'''

IDENTITY = '''query($key: String!) {
  viewer { id name displayName app }
  organization { urlKey }
  teams(filter: { key: { eq: $key } }) { nodes { id key name } }
}'''


class LinearConnector(Connector):
    """Verbindung zu genau einem Team; Issue 12 im Team SLE heißt dort SLE-12."""
    name = 'linear'
    token_key = 'LINEAR_ANALYST_TOKEN'
    capabilities = frozenset({'single_phase_enforced', 'threaded_replies', 'push_events'})

    def __init__(self, project_url, token, transport=None):
        """Verbindet sich und prüft Workspace, Team und Identität.

        Args:
            project_url (str): URL des Teams.
            token (str): Zugangstoken der Quelle.
            transport (Callable | None): Ersatz für die Netzwerkschicht, zum Beispiel in Tests.

        Raises:
            AccessError: Wenn das Team nicht passt oder der Zugang keine App ist.
        """
        workspace, key = project_location(project_url)
        self.token, self.key = token, key
        self.call = transport or Transport(token)
        data = self.call(IDENTITY, {'key': key})
        self.user = data.get('viewer')
        teams = (data.get('teams') or {}).get('nodes') or []
        if not isinstance(self.user, dict) or (data.get('organization') or {}).get('urlKey') != workspace \
                or len(teams) != 1 or teams[0].get('key') != key:
            raise AccessError('Linear-Antwort passt nicht zum beauftragten Workspace und Team.')
        if self.user.get('app') is not True:
            raise AccessError('Zugang ist kein App-Akteur dieses Workspaces; keine persönliche Anmeldung als Ersatz.')
        self.team = teams[0]
        # Dieselben Schlüssel, die der Dispatcher vom GitLab-Projekt liest. Linear kennt kein Repository,
        # deshalb kommt der Hauptbranch aus dem lokalen Checkout.
        self.project = {'id': key, 'web_url': f'https://linear.app/{workspace}/team/{key}'}
        self.workspace = workspace

    # --- Adressen ---------------------------------------------------------
    def identifier(self, iid):
        """Bildet die Linear-Kennung aus der Nummer, zum Beispiel "SLE-12".

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            str: Die Kennung.
        """
        return f'{self.key}-{positive(iid)}'

    def issue_url(self, iid):
        """Bildet die Webadresse eines Issues.

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            str: Die URL.
        """
        return f'https://linear.app/{self.workspace}/issue/{self.identifier(iid)}'

    def same_issue(self, reference, iid):
        """Prüft, ob ein Verweis auf genau dieses Issue zeigt.

        Linear hängt an die Adresse oft den Titel an: /issue/SLE-12/ein-titel.

        Args:
            reference (str): Zu prüfende URL.
            iid (int): Nummer des Feature-Issues.

        Returns:
            bool: True, wenn beide dasselbe Issue meinen.
        """
        try:
            value = urlsplit(reference)
            parts = value.path.strip('/').split('/')
            return (value.scheme == 'https' and value.netloc.lower() == 'linear.app' and len(parts) >= 3
                    and parts[0] == self.workspace and parts[1] == 'issue' and parts[2] == self.identifier(iid))
        except (ValueError, TypeError, AccessError):
            return False

    # --- Lesen ------------------------------------------------------------
    def _raw_issue(self, iid):
        """Liest ein Issue so, wie Linear es liefert.

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            dict: Das Issue.

        Raises:
            AccessError: Wenn es nicht zum gebundenen Team gehört.
        """
        data = self.call(f'query($id: String!) {{ issue(id: $id) {{ {ISSUE_FIELDS} }} }}', {'id': self.identifier(iid)})
        issue = data.get('issue')
        if not isinstance(issue, dict) or (issue.get('team') or {}).get('key') != self.key:
            raise AccessError('Issue gehört nicht zum gebundenen Team.')
        return issue

    @staticmethod
    def _normalize(issue):
        """Bringt ein Linear-Issue in die gemeinsame Form aller Connectoren.

        Args:
            issue (dict): Issue, wie Linear es liefert.

        Returns:
            dict: iid, title, description, state (opened/closed), labels, updated_at und weitere Angaben.
        """
        closed = any(issue.get(k) for k in ('completedAt', 'canceledAt', 'archivedAt'))
        return {'iid': int(issue['number']), 'identifier': issue['identifier'], 'id': issue['id'],
                'title': issue.get('title'), 'description': issue.get('description') or '',
                'state': 'closed' if closed else 'opened', 'web_url': issue.get('url'),
                'labels': [label['name'] for label in (issue.get('labels') or {}).get('nodes', [])],
                'updated_at': issue['updatedAt']}

    def check(self):
        """Nennt den angemeldeten Bot; das Verbinden selbst hat den Lesezugang schon geprüft.

        Returns:
            dict: Angaben zu Bot und Team. Schreiben wird nicht ausprobiert.
        """
        return {'bot': {k: self.user.get(k) for k in ('id', 'name', 'displayName')},
                'project_id': self.key, 'read_access_verified': True, 'write_access_verified': False}

    def show(self, iid):
        """Liest ein Issue in der gemeinsamen Form.

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            dict: Das Issue.
        """
        return self._normalize(self._raw_issue(iid))

    def _pages(self, query, variables, path):
        """Liest eine Liste über alle Seiten hinweg.

        Linear gibt zu jeder Seite einen "Cursor" zurück, mit dem man die nächste anfragt.

        Args:
            query (str): GraphQL-Text mit der Variablen $after.
            variables (dict): Übrige Werte für die Platzhalter.
            path (tuple[str, ...]): Weg zur Liste in der Antwort, zum Beispiel ("issue", "comments").

        Yields:
            list[dict]: Die Einträge einer Seite.

        Raises:
            AccessError: Bei einer unerwarteten Antwort oder mehr als 100 Seiten.
        """
        after = None
        for _ in range(100):
            data = self.call(query, dict(variables, after=after))
            for step in path:
                data = (data or {}).get(step)
            if not isinstance(data, dict) or not isinstance(data.get('nodes'), list):
                raise AccessError('Unerwartete Linear-Listenantwort.')
            yield data['nodes']
            info = data.get('pageInfo') or {}
            if not info.get('hasNextPage'):
                return
            after = info.get('endCursor')
        raise AccessError('Mehr als 100 Seiten; Auswahl vor weiterer Verarbeitung begrenzen.')

    def comments(self, iid, page=1):
        """Liest eine Seite Kommentare, so wie Linear sie liefert.

        Args:
            iid (int): Nummer des Feature-Issues.
            page (int): Seitennummer ab 1.

        Returns:
            dict: Seitennummer, Kommentare und ob es weitere Seiten geben kann.

        Raises:
            AccessError: Bei einer ungültigen Seitennummer.
        """
        if page < 1:
            raise AccessError('Positive Seitennummer angeben.')
        query = '''query($id: String!, $after: String) { issue(id: $id) { team { key }
          comments(first: 100, after: $after, orderBy: createdAt) {
            nodes { id body createdAt updatedAt url parent { id } user { id name displayName } }
            pageInfo { hasNextPage endCursor } } } }'''
        self._raw_issue(iid)  # erst prüfen, ob das Issue zum Team gehört, dann den Dialog lesen
        pages = self._pages(query, {'id': self.identifier(iid)}, ('issue', 'comments'))
        for number, nodes in enumerate(pages, 1):
            if number == page:
                break
        else:
            nodes = []  # weniger Seiten vorhanden als angefragt
        nodes = sorted(nodes, key=lambda c: c['createdAt'])
        return {'page': page, 'may_have_more': len(nodes) == 100, 'comments': nodes}

    def contributions(self, iid):
        """Liest alle Kommentare; eine Antwort nennt den Kommentar, auf den sie sich bezieht.

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            list[Contribution]: Die Kommentare, älteste zuerst.
        """
        query = '''query($id: String!, $after: String) { issue(id: $id) { team { key }
          comments(first: 100, after: $after, orderBy: createdAt) {
            nodes { id body createdAt parent { id } user { id name displayName } botActor { id name } }
            pageInfo { hasNextPage endCursor } } } }'''
        self._raw_issue(iid)
        result = []
        for nodes in self._pages(query, {'id': self.identifier(iid)}, ('issue', 'comments')):
            for c in nodes:
                user = c.get('user') or {}
                if c.get('botActor') or not user:
                    author = Actor(id=str((c.get('botActor') or {}).get('id', '')), name=(c.get('botActor') or {}).get('name') or '',
                                   kind=AUTOMATION)
                else:
                    author = Actor(id=str(user.get('id', '')), name=user.get('name') or user.get('displayName') or '',
                                   kind=BOT if user.get('id') == self.user.get('id') else HUMAN,
                                   is_self=user.get('id') == self.user.get('id'))
                result.append(self.contribution(c.get('id'), author, c.get('createdAt'), c.get('body'),
                                                (c.get('parent') or {}).get('id')))
        return sorted(result, key=lambda c: c.created_at)

    def history(self, iid):
        """Liest den Änderungsverlauf eines Issues; daraus geht hervor, wer ein Label gesetzt hat.

        Args:
            iid (int): Nummer des Feature-Issues.

        Yields:
            dict: Ein Verlaufseintrag nach dem anderen.
        """
        query = '''query($id: String!, $after: String) { issue(id: $id) {
          history(first: 100, after: $after) {
            nodes { id createdAt addedLabelIds removedLabelIds actor { id app } botActor { id } }
            pageInfo { hasNextPage endCursor } } } }'''
        for nodes in self._pages(query, {'id': self.identifier(iid)}, ('issue', 'history')):
            yield from nodes

    def label_ids(self, names):
        """Übersetzt Labelnamen in die Kennungen von Linear.

        Ein Label des Teams hat Vorrang vor einem gleichnamigen Label des Workspaces.

        Args:
            names (list[str]): Labelnamen.

        Returns:
            dict[str, str]: Name und Kennung.

        Raises:
            AccessError: Wenn ein Label nicht eingerichtet ist.
        """
        query = '''query($names: [String!], $after: String) {
          issueLabels(first: 100, after: $after, filter: { name: { in: $names } }) {
            nodes { id name isGroup team { key } } pageInfo { hasNextPage endCursor } } }'''
        found = {}
        for nodes in self._pages(query, {'names': list(names)}, ('issueLabels',)):
            for label in nodes:
                team = (label.get('team') or {}).get('key')
                if label.get('isGroup') or team not in (None, self.key):
                    continue
                found.setdefault(label['name'], {})[team] = label['id']
        result = {}
        for name in names:
            options = found.get(name, {})
            if self.key in options:
                result[name] = options[self.key]
            elif None in options:
                result[name] = options[None]
            else:
                raise AccessError(f'Label {name} ist im Team {self.key} nicht eingerichtet.')
        return result

    # --- Schreiben --------------------------------------------------------
    def write(self, iid, kind, body, expected=None):
        """Schreibt einen Kommentar oder ersetzt die Beschreibung.

        Args:
            iid (int): Nummer des Feature-Issues.
            kind (str): "comment" für einen Kommentar, sonst wird die Beschreibung ersetzt.
            body (str): Neuer Text.
            expected (str | None): Zuletzt gelesener Stand (updatedAt) des Issues.

        Returns:
            dict: Antwort von Linear.

        Raises:
            AccessError: Wenn der Text unzulässig ist oder das Issue inzwischen geändert wurde.
        """
        guard_text(body, self.token)
        current = self._raw_issue(iid)
        if kind == 'comment':
            data = self.call('''mutation($input: CommentCreateInput!) {
              commentCreate(input: $input) { success comment { id url } } }''',
                             {'input': {'issueId': current['id'], 'body': body}})
            return self._success(data, 'commentCreate')
        if not expected or current.get('updatedAt') != expected:
            raise AccessError('Issue wurde zwischenzeitlich geändert; neu lesen und Entwurf abgleichen.')
        # Wie GitLab kann Linear nicht "nur ändern, wenn unverändert"; die Sitzung muss die Schreiber abstimmen.
        return self._update(current['id'], {'description': body})

    def phase(self, iid, name, expected):
        """Setzt ein Phasenlabel und entfernt die anderen Phasenlabels.

        Args:
            iid (int): Nummer des Feature-Issues.
            name (str): Neue Phase.
            expected (str | None): Zuletzt gelesener Stand (updatedAt) des Issues.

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
        names = list(add) + list(remove)
        if not names:
            raise AccessError('Mindestens ein hinzuzufügendes oder zu entfernendes Label angeben.')
        if any(not n.strip() or self.token in n for n in names):
            raise AccessError('Ungültiger Labelname.')
        ids = self.label_ids(names)
        current = self._raw_issue(iid)
        changes = {}
        if add:
            changes['addedLabelIds'] = [ids[n] for n in add]
        if remove:
            changes['removedLabelIds'] = [ids[n] for n in remove]
        return self._update(current['id'], changes)

    def _update(self, issue_id, changes):
        """Ändert ein Issue.

        Args:
            issue_id (str): Interne Kennung von Linear, nicht die Nummer.
            changes (dict): Zu ändernde Felder.

        Returns:
            dict: Das Issue nach der Änderung in der gemeinsamen Form.
        """
        data = self.call(f'''mutation($id: String!, $input: IssueUpdateInput!) {{
          issueUpdate(id: $id, input: $input) {{ success issue {{ {ISSUE_FIELDS} }} }} }}''',
                         {'id': issue_id, 'input': changes})
        result = self._success(data, 'issueUpdate')
        return self._normalize(result['issue']) if result.get('issue') else result

    @staticmethod
    def _success(data, name):
        """Prüft, dass Linear eine Änderung bestätigt hat.

        Args:
            data (dict): Antwortdaten.
            name (str): Name der GraphQL-Operation.

        Returns:
            dict: Das Ergebnis der Operation.

        Raises:
            AccessError: Wenn die Bestätigung fehlt.
        """
        result = data.get(name)
        if not isinstance(result, dict) or result.get('success') is not True:
            raise AccessError('Linear hat die Änderung nicht bestätigt.')
        return result

    # --- Unterstützung für den Dispatcher ----------------------------------
    def candidates(self, enabled_at, label=ENTRY):
        """Sucht offene Issues, bei denen ein Mensch das Startlabel zuletzt gesetzt hat.

        Das Label muss die einzige RE-Phase sein. Labels, die eine App gesetzt hat, zählen nicht.

        Args:
            enabled_at (str): Zeitpunkt (ISO); ältere Ereignisse zählen nicht.
            label (str): Gesuchtes Label.

        Yields:
            tuple[int, str]: Issue-Nummer und Kennung des Verlaufseintrags.

        Raises:
            ValueError: Wenn Linear ein Issue eines anderen Teams liefert.
        """
        query = f'''query($key: String!, $after: String) {{
          issues(first: 100, after: $after, filter: {{
            team: {{ key: {{ eq: $key }} }},
            labels: {{ some: {{ name: {{ eq: "{label}" }} }} }},
            state: {{ type: {{ nin: {json.dumps(CLOSED_STATES)} }} }} }}) {{
            nodes {{ {ISSUE_FIELDS} }} pageInfo {{ hasNextPage endCursor }} }} }}'''
        label_id = None
        start = datetime.fromisoformat(enabled_at)
        for nodes in self._pages(query, {'key': self.key}, ('issues',)):
            for raw in nodes:
                if (raw.get('team') or {}).get('key') != self.key:
                    raise ValueError('Issue gehört nicht zum gebundenen Team.')
                issue = self._normalize(raw)
                if issue['state'] != 'opened' or not sole_phase(issue['labels'], label):
                    continue
                if label_id is None:
                    label_id = self.label_ids([label])[label]
                relevant = [h for h in self.history(issue['iid'])
                            if label_id in (h.get('addedLabelIds') or []) + (h.get('removedLabelIds') or [])]
                if relevant:
                    event = max(relevant, key=lambda h: h['createdAt'])
                    actor = event.get('actor') or {}
                elif label != ENTRY:
                    continue  # eine Freigabe ist immer eine spätere Änderung, nie Teil des Anlegens
                else:
                    # Linear schreibt keinen Verlaufseintrag für Labels, die beim Anlegen des Issues gesetzt werden:
                    # Dann ist das Anlegen selbst das RE-Eingang-Ereignis.
                    event = {'id': raw['id'], 'createdAt': raw.get('createdAt') or '',
                             'addedLabelIds': [label_id]}
                    actor = raw.get('creator') or {}
                if not event['createdAt']:
                    continue
                if (label_id in (event.get('addedLabelIds') or []) and actor.get('id')
                        and actor['id'] != self.user['id'] and actor.get('app') is not True
                        and not event.get('botActor')
                        and datetime.fromisoformat(event['createdAt'].replace('Z', '+00:00')) >= start):
                    yield issue['iid'], event['id']


Analyst = LinearConnector  # unter diesem Namen verwenden ihn der ältere Helfer und der Dispatcher

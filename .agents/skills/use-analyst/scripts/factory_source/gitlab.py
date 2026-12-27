"""GitLab connector: one project, its project bot, issues with labels and notes."""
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

# GitLab keeps the draft state of a merge request in its title.
DRAFT = 'Draft: '
# detailed_merge_status: GitLab checks a merge request in the background, also right after the draft ends.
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
MERGE_WAIT, MERGE_PAUSE = 300, 5  # seconds


def project_location(url):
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
    return project_location(url)[0], token


class Transport:
    def __init__(self, base, token):
        self.base, self.token = base, token
        self.opener = opener('GitLab')

    def __call__(self, method, endpoint, payload=None):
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
    name = 'gitlab'
    token_key = 'GITLAB_ANALYST_TOKEN'
    capabilities = frozenset({'threaded_replies', 'push_events', 'personal_access'})

    def __init__(self, project_url, token, transport=None, personal=False):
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

    # --- addressing -------------------------------------------------------
    def issue_path(self, iid):
        positive(iid)
        return self.prefix + f'issues/{iid}'

    def issue_url(self, iid):
        return self.project['web_url'] + f'/-/issues/{iid}'

    def same_issue(self, reference, iid):
        try:
            value, project = urlsplit(reference), urlsplit(self.project['web_url'])
            prefix = project.path.rstrip('/')
            return (value.scheme == project.scheme and value.netloc.lower() == project.netloc.lower()
                    and value.path.rstrip('/') in {f'{prefix}/-/issues/{iid}', f'{prefix}/-/work_items/{iid}'})
        except (ValueError, TypeError, KeyError):
            return False

    # --- reading ----------------------------------------------------------
    def check(self):
        return {'bot': {k: self.user.get(k) for k in ('id', 'username', 'name')},
                'project_id': self.project['id'], 'read_access_verified': True,
                'write_access_verified': False}

    def show(self, iid):
        issue = self.call('GET', self.issue_path(iid))
        if not isinstance(issue, dict):
            raise AccessError('Unerwartete Issue-Antwort.')
        return issue

    def open_issues(self):
        return list(self.pages(self.prefix + 'issues?' + urlencode({'state': 'opened'})))

    def comments(self, iid, page=1):
        positive(page, 'Seitennummer')
        notes = self.call('GET', self.issue_path(iid) + '/notes?' + urlencode({'page': page, 'per_page': 100, 'sort': 'asc'}))
        if not isinstance(notes, list):
            raise AccessError('Unerwartete Kommentar-Antwort.')
        return {'page': page, 'may_have_more': len(notes) == 100, 'comments': notes}

    def pages(self, endpoint):
        for page in range(1, 101):
            data = self.call('GET', endpoint + ('&' if '?' in endpoint else '?') + urlencode({'per_page': 100, 'page': page}))
            if not isinstance(data, list):
                raise ValueError('Unerwartete GitLab-Listenantwort.')
            yield from data
            if len(data) < 100:
                return
        raise ValueError('Mehr als 100 Seiten; Auswahl vor weiterer Verarbeitung begrenzen.')

    def actor(self, user):
        user = user or {}
        kind = BOT if user.get('bot') else HUMAN
        return Actor(id=str(user.get('id', '')), name=user.get('name') or user.get('username') or '',
                     kind=kind, is_self=user.get('id') == self.user.get('id'))

    def contributions(self, iid):
        """Notes grouped by discussion: a reply points to the first note of its thread."""
        result = []
        for discussion in self.pages(self.issue_path(iid) + '/discussions'):
            notes = [n for n in discussion.get('notes') or [] if not n.get('system')]
            for index, note in enumerate(notes):
                result.append(self.contribution(note.get('id'), self.actor(note.get('author')), note.get('created_at'),
                                                note.get('body'), notes[0].get('id') if index else None))
        return sorted(result, key=lambda c: c.created_at)

    # --- writing ----------------------------------------------------------
    def create_issue(self, title, body):
        """A new issue without labels, assigned to the person this access belongs to."""
        guard_text(title + body, self.token)
        return self.call('POST', self.prefix + 'issues',
                         {'title': title, 'description': body, 'assignee_ids': [self.user['id']]})

    def write(self, iid, kind, body, expected=None):
        guard_text(body, self.token)
        endpoint = self.issue_path(iid)
        if kind == 'comment':
            return self.call('POST', endpoint + '/notes', {'body': body})
        current = self.show(iid)
        if not expected or current.get('updated_at') != expected:
            raise AccessError('Issue wurde zwischenzeitlich geändert; neu lesen und Entwurf abgleichen.')
        # GitLab offers no atomic compare-and-swap here; the session must coordinate writers.
        return self.call('PUT', endpoint, {'description': body})

    def phase(self, iid, name, expected):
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
        except AccessError:  # still under review, so nobody merges it by accident
            if title.startswith(DRAFT):
                self.call('PUT', path, {'title': title})
            raise
        return found[0]['web_url']

    def _wait_until_mergeable(self, path):
        """GitLab refuses a merge while it still checks; everything else needs a person and is named."""
        for remaining in range(MERGE_WAIT // MERGE_PAUSE, -1, -1):
            request = self.call('GET', path)
            status = request.get('detailed_merge_status') if isinstance(request, dict) else None
            if status in (None, 'mergeable'):  # None: a GitLab before 15.6; the merge call itself decides
                return
            if status not in STILL_CHECKING or not remaining:
                raise AccessError(MERGE_OBSTACLES.get(status, f'GitLab meldet den Merge Request als nicht mergebar ({status}).'))
            time.sleep(MERGE_PAUSE)

    def may_merge(self):
        """Whether GitLab lets this account merge into the default branch."""
        branch = self.call('GET', self.prefix + 'repository/branches/' + quote(self.project['default_branch'], safe=''))
        # can_push is true for whoever may push here; developers_can_merge opens the merge for the role Developer.
        return bool(branch.get('can_push') or branch.get('developers_can_merge') or not branch.get('protected'))

    def missing_labels(self):
        existing = {label.get('name') for label in self.pages(self.prefix + 'labels')}
        return [name for name in PHASE_LABELS if name not in existing]

    def setup_labels(self):
        """Create the missing phase labels of the repository; existing ones keep colour and text."""
        existing = {label.get('name') for label in self.pages(self.prefix + 'labels')}
        created = []
        for name, (color, description) in PHASE_LABELS.items():
            if name not in existing:
                self.call('POST', self.prefix + 'labels', {'name': name, 'color': '#' + color, 'description': description})
                created.append(name)
        return {'created': created, 'existing': [n for n in PHASE_LABELS if n in existing]}

    # --- dispatcher support ----------------------------------------------
    def candidates(self, enabled_at, label=ENTRY):
        """Yield (iid, event id) for each open issue whose latest `label` (default RE-Eingang) was added by a human."""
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
            event = max(events, key=lambda e: e['id'])
            if (event.get('action') == 'add' and event.get('user', {}).get('id') != self.user['id']
                    and not (event.get('user') or {}).get('bot')
                    and datetime.fromisoformat(event['created_at'].replace('Z', '+00:00')) >= start):
                yield iid, event['id']


Analyst = GitLabConnector  # name the older helper and dispatcher use

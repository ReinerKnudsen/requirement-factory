"""Der Webserver der Klärungs-UI. Er ist nur auf diesem Rechner erreichbar (127.0.0.1).

Er übersetzt zwischen Browser und Workspace: Eine Adresse wie /api/features/12/pbis wird zu
workspace.pbis(12), das Ergebnis geht als JSON zurück. Fachliche Logik steht hier nicht.
"""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from factory_source.common import AccessError

from .access import Outdated
from .chat import Chat

UI = Path(__file__).with_name('ui')
FILES = {'/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'),
         '/phases.js': ('phases.js', 'text/javascript'), '/text.js': ('text.js', 'text/javascript'),
         '/answer.js': ('answer.js', 'text/javascript'), '/notes.js': ('notes.js', 'text/javascript'),
         '/chat.js': ('chat.js', 'text/javascript'), '/open.js': ('open.js', 'text/javascript'),
         '/ui-draft.js': ('ui-draft.js', 'text/javascript'),
         '/style.css': ('style.css', 'text/css')}
FEATURE = re.compile(r'/api/features/([1-9]\d{0,8})(/answer|/phase|/pbis|/entries|/ui)?')
# Eine Seite eines UI-Entwurfs, für den Rahmen im Reiter "UI-Entwurf".
DRAFT = re.compile(r'/ui/([1-9]\d{0,8})/([0-9a-f]{40})/(\w[\w.-]*\.html)')
PAGE_POLICY = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
               "img-src 'self' data:; frame-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
# Einen Entwurf schreibt eine KI, und er führt Skripte aus. Die Sandbox gibt ihm eine eigene Herkunft: Er kann
# weder diesen Server aufrufen noch lesen, was die Seite um ihn herum speichert, und er lädt nichts nach.
DRAFT_POLICY = ("sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                "img-src data:; font-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'self'")
MAX_BODY = 200_000


class Handler(BaseHTTPRequestHandler):
    """Beantwortet die Anfragen des Browsers; für jede Anfrage entsteht ein neues Objekt."""
    workspace = None  # setzt create_server
    chat = None

    def do_GET(self):
        """Nimmt lesende Anfragen an; diesen Namen gibt die Standardbibliothek vor."""
        self._respond(self._get)

    def do_POST(self):
        """Nimmt schreibende Anfragen an; diesen Namen gibt die Standardbibliothek vor."""
        self._respond(self._post)

    def _get(self, path):
        """Liefert Dateien der Webseite und Daten.

        Args:
            path (str): Pfad der angefragten Adresse.
        """
        if path in FILES:
            name, content_type = FILES[path]
            return self._send(200, (UI / name).read_bytes(), content_type)
        if path == '/api/overview':
            return self._json(200, self.workspace.overview())
        if path == '/api/chat':
            return self._json(200, self.chat.state())
        match = FEATURE.fullmatch(path)
        if match and not match[2]:
            return self._json(200, self.workspace.feature(int(match[1])))
        if match and match[2] == '/pbis':
            return self._json(200, self.workspace.pbis(int(match[1])))
        if match and match[2] == '/entries':
            return self._json(200, self.workspace.entries(int(match[1])))
        if match and match[2] == '/ui':
            return self._json(200, self.workspace.ui(int(match[1])))
        page = DRAFT.fullmatch(path)
        if page:
            script = (UI / 'annotate.js').read_text(encoding='utf-8')
            html = self.workspace.ui_page(int(page[1]), page[2], page[3])
            return self._send(200, f'{html}\n<script>\n{script}</script>\n'.encode(), 'text/html', DRAFT_POLICY)
        return self._json(404, {'error': 'Nicht gefunden.'})

    def _post(self, path):
        """Nimmt Token, Chatfragen, Antworten und Labelwechsel entgegen.

        Args:
            path (str): Pfad der angefragten Adresse.
        """
        # Eine fremde Webseite kann ein einfaches Formular an localhost senden, JSON aber nur nach
        # Rückfrage des Browsers.
        if self.headers.get_content_type() != 'application/json':
            return self._json(415, {'error': 'JSON erwartet.'})
        length = int(self.headers.get('Content-Length') or 0)
        if not 0 < length <= MAX_BODY:
            return self._json(413, {'error': 'Der Text ist leer oder zu lang.'})
        data = json.loads(self.rfile.read(length))
        if path == '/api/token':
            self.workspace.save_token(str(data['token']))
            return self._json(200, {})
        if path == '/api/chat':
            self.chat.ask(str(data['text']))
            return self._json(200, self.chat.state())
        if path in ('/api/chat/stop', '/api/chat/reset'):
            self.chat.stop() if path.endswith('stop') else self.chat.reset()
            return self._json(200, self.chat.state())
        match = FEATURE.fullmatch(path)
        if match and match[2] == '/phase':
            return self._json(200, self.workspace.set_phase(int(match[1]), data['phase'], data['version']))
        if match and match[2] == '/answer':
            return self._json(200, self.workspace.answer(int(match[1]), str(data['text']), data['last_seen']))
        return self._json(404, {'error': 'Nicht gefunden.'})

    def _respond(self, action):
        """Prüft die Herkunft, führt die Anfrage aus und übersetzt Fehler in HTTP-Antworten.

        Args:
            action (Callable): _get oder _post.
        """
        try:
            # Andere Servernamen ablehnen, damit keine Webseite diesen Server über einen eigenen DNS-Namen erreicht.
            if self.headers.get('Host') not in {f'{name}:{self.server.server_port}' for name in ('127.0.0.1', 'localhost')}:
                return self._json(403, {'error': 'Nur lokal erreichbar.'})
            return action(urlsplit(self.path).path)
        except ConnectionError:
            return None  # der Browser hat die Seite inzwischen geschlossen
        except Outdated as error:
            return self._json(409, {'error': str(error)})
        except AccessError as error:
            return self._json(502, {'error': str(error)})
        except (KeyError, TypeError, ValueError):
            return self._json(400, {'error': 'Die Anfrage oder die Antwort der Quelle ist nicht auswertbar.'})

    def _json(self, status, data):
        """Schickt Daten als JSON.

        Args:
            status (int): HTTP-Status.
            data (dict): Die Daten.
        """
        self._send(status, json.dumps(data, ensure_ascii=False).encode(), 'application/json')

    def _send(self, status, body, content_type, policy=PAGE_POLICY):
        """Schickt eine Antwort mit den Kopfzeilen, die den Browser absichern.

        Args:
            status (int): HTTP-Status.
            body (bytes): Inhalt.
            content_type (str): Art des Inhalts, zum Beispiel "text/html".
            policy (str): Regeln, was die Seite laden und ausführen darf.
        """
        self.send_response(status)
        self.send_header('Content-Type', content_type + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', policy)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        """Unterdrückt die übliche Zeile je Anfrage im Terminal.

        Args:
            *args (Any): Angaben der Standardbibliothek; hier ohne Bedeutung.
        """
        pass  # das Terminal ruhig halten


def create_server(workspace, port):
    """Baut den Server für ein Fachprojekt.

    Args:
        workspace (Workspace): Das Fachprojekt.
        port (int): Port auf 127.0.0.1.

    Returns:
        ThreadingHTTPServer: Der noch nicht gestartete Server.
    """
    handler = type('BoundHandler', (Handler,), {'workspace': workspace, 'chat': Chat(workspace)})
    return ThreadingHTTPServer(('127.0.0.1', port), handler)

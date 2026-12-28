"""Was jeder Connector der Factory anbietet.

Die Klasse Connector hat zwei Teile:

1. Grundbausteine (show, comments, write, phase, ...). Hier wirft jede Methode
   NotImplementedError; GitHub, GitLab und Linear füllen sie jeweils selbst.
2. Operationen der Factory (feature, overview, update_draft, ...). Sie sind nur einmal
   geschrieben und benutzen die Grundbausteine. Deshalb verhalten sich alle Quellen gleich.
"""
from __future__ import annotations

from dataclasses import replace

from .common import AccessError
from .model import Contribution, Feature, as_dict, question_ids, split_phase
from .ticket import merge_draft, request_of


class Connector:
    """Gemeinsame Oberklasse von GitHubConnector, GitLabConnector und LinearConnector.

    Attributes:
        name (str): Name der Quelle.
        token_key (str): Name der Token-Variablen in .env.analyst.
        capabilities (frozenset[str]): Besonderheiten der Quelle, zum Beispiel "threaded_replies".
    """
    name = ''            # Name in der Registry, zum Beispiel "github"
    token_key = ''       # übliche Variable in .env.analyst
    capabilities = frozenset()

    # --- Grundbausteine, die jeder Connector selbst umsetzt ---------------
    def check(self):
        """Prüft, dass der Zugang funktioniert, und nennt den angemeldeten Benutzer.

        Returns:
            dict: Angaben zum Bot und zum Projekt.
        """
        raise NotImplementedError

    def show(self, iid):
        """Liest ein Issue.

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            dict: Das Issue in der gemeinsamen Form (iid, title, description, state, labels, updated_at,
            ...).
        """
        raise NotImplementedError

    def comments(self, iid, page=1):
        """Liest eine Seite der Kommentare, so wie die Quelle sie liefert.

        Args:
            iid (int): Nummer des Feature-Issues.
            page (int): Seitennummer ab 1.

        Returns:
            dict: Seitennummer, Kommentare und ob es weitere Seiten geben kann.
        """
        raise NotImplementedError

    def write(self, iid, kind, body, expected=None):
        """Schreibt einen Kommentar oder ersetzt die Beschreibung.

        Args:
            iid (int): Nummer des Feature-Issues.
            kind (str): "comment" oder "describe".
            body (str): Neuer Text.
            expected (str | None): Zuletzt gelesener Stand; nötig bei "describe".

        Returns:
            dict: Antwort der Quelle.
        """
        raise NotImplementedError

    def phase(self, iid, name, expected):
        """Setzt ein Phasenlabel und entfernt die anderen Phasenlabels.

        Args:
            iid (int): Nummer des Feature-Issues.
            name (str): Neue Phase, zum Beispiel "RE-Analyse".
            expected (str): Zuletzt gelesener Stand des Issues.

        Returns:
            dict: Das Issue nach der Änderung.
        """
        raise NotImplementedError

    def issue_url(self, iid):
        """Bildet die Webadresse eines Issues.

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            str: Die URL.
        """
        raise NotImplementedError

    def same_issue(self, reference, iid):
        """Prüft, ob ein Verweis auf genau dieses Issue zeigt.

        Args:
            reference (str): Zu prüfende URL.
            iid (int): Nummer des Feature-Issues.

        Returns:
            bool: True, wenn beide dasselbe Issue meinen.
        """
        raise NotImplementedError

    def candidates(self, enabled_at):
        """Sucht Issues, bei denen ein Mensch das Startlabel gesetzt hat.

        Args:
            enabled_at (str): Zeitpunkt (ISO); ältere Ereignisse zählen nicht.

        Yields:
            tuple: Issue-Nummer und Kennung des Label-Ereignisses.
        """
        raise NotImplementedError

    def open_issues(self):
        """Liest alle offenen Issues.

        Returns:
            list[dict]: Issues in derselben Form wie bei show().
        """
        raise NotImplementedError  # gleiche Form wie bei show()

    def contributions(self, iid):
        """Liest alle Kommentare eines Issues im Modell der Factory.

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            list[Contribution]: Die Kommentare.
        """
        raise NotImplementedError

    # Öffnet den Pull/Merge Request eines Worker-Branches oder findet den offenen; gibt seine URL zurück.
    # Er bleibt bis merge_change_request ein Entwurf, damit niemand versehentlich eine unfertige
    # Ausarbeitung mergt. Tracker ohne Code-Hosting (Linear) bieten das nicht an.
    def change_request(self, branch, base, title, body):
        """Öffnet den Pull/Merge Request eines Branches oder findet den bereits offenen.

        Args:
            branch (str): Branch des Workers.
            base (str): Zielbranch, meist main.
            title (str): Titel des Requests.
            body (str): Beschreibung des Requests.

        Returns:
            str: URL des Requests.
        """
        raise NotImplementedError

    def merge_change_request(self, branch, base):
        """Mergt den offenen Request eines Branches.

        Args:
            branch (str): Branch des Workers.
            base (str): Zielbranch.

        Returns:
            str: URL des gemergten Requests.
        """
        raise NotImplementedError

    # --- Operationen der Factory ---------------------------------------
    def feature(self, iid):
        """Liest ein Issue und übersetzt es in ein Feature.

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            Feature: Das Feature im Modell der Factory.
        """
        return self.to_feature(self.show(iid))

    def open_features(self):
        """Liest alle offenen Issues als Features.

        Returns:
            list[Feature]: Die offenen Features.
        """
        return [self.to_feature(issue) for issue in self.open_issues()]

    def overview(self):
        """Listet alle offenen Features in Kurzform auf.

        Der Analyst erkennt damit Überschneidungen, ohne jedes Issue vollständig zu lesen.

        Returns:
            list[dict]: Je Feature Nummer, Titel, Phase, URL und Anliegen, nach Nummer sortiert.
        """
        return [{'ref': f.ref, 'title': f.title, 'phase': f.phase, 'url': f.url, 'request': request_of(f.body)}
                for f in sorted(self.open_features(), key=lambda f: f.ref)]

    def to_feature(self, issue):
        """Übersetzt ein Issue der Quelle in ein Feature.

        Args:
            issue (dict): Issue in der gemeinsamen Form von show().

        Returns:
            Feature: Das Feature; phase ist None, wenn kein oder mehr als ein Phasenlabel gesetzt ist.
        """
        phase, others = split_phase(issue.get('labels') or [])
        return Feature(ref=int(issue['iid']), url=issue.get('web_url') or self.issue_url(int(issue['iid'])),
                       title=issue.get('title') or '', body=issue.get('description') or '',
                       phase=phase, labels=others, version=issue.get('updated_at') or '',
                       open=issue.get('state') == 'opened')

    def add_contribution(self, iid, body):
        """Schreibt einen Kommentar.

        Args:
            iid (int): Nummer des Feature-Issues.
            body (str): Text des Kommentars.

        Returns:
            dict: Antwort der Quelle.
        """
        return self.write(iid, 'comment', body)

    def update_draft(self, iid, draft, expected_version):
        """Ersetzt nur den Factory-Abschnitt der Beschreibung (siehe ticket.py).

        Was Menschen in die Beschreibung geschrieben haben, bleibt unverändert.

        Args:
            iid (int): Nummer des Feature-Issues.
            draft (str): Neuer Entwurf.
            expected_version (str): Stand des Issues, den der Aufrufer zuletzt gelesen hat.

        Returns:
            dict: Antwort der Quelle.

        Raises:
            AccessError: Wenn das Issue inzwischen geändert wurde.
        """
        current = self.show(iid)
        if not expected_version or current.get('updated_at') != expected_version:
            raise AccessError('Issue wurde zwischenzeitlich geändert; neu lesen und Entwurf abgleichen.')
        return self.write(iid, 'describe', merge_draft(current.get('description') or '', draft), expected_version)

    def set_phase(self, iid, name, expected_version):
        """Setzt die Phase; gleichbedeutend mit phase(), aber mit sprechendem Namen.

        Args:
            iid (int): Nummer des Feature-Issues.
            name (str): Neue Phase.
            expected_version (str): Stand des Issues, den der Aufrufer zuletzt gelesen hat.

        Returns:
            dict: Das Issue nach der Änderung.
        """
        return self.phase(iid, name, expected_version)

    @staticmethod
    def contribution(id, author, created_at, body, reply_to=None):
        """Baut aus den Einzelangaben einer Quelle einen Kommentar im Modell der Factory.

        Args:
            id (str | int): Kennung des Kommentars.
            author (Actor | None): Verfasser.
            created_at (str): Zeitpunkt (ISO).
            body (str): Text.
            reply_to (str | int | None): Kennung des Kommentars, auf den geantwortet wird.

        Returns:
            Contribution: Der Kommentar samt den darin gefundenen Fragen-IDs.
        """
        return Contribution(id=str(id), author=author, created_at=created_at or '', body=body or '',
                            reply_to=str(reply_to) if reply_to else None, question_ids=question_ids(body))

    def summary(self, iid):
        """Liest ein Feature mit seinem Dialog, so wie der Analyst es braucht.

        Args:
            iid (int): Nummer des Feature-Issues.

        Returns:
            dict: "feature" und "contributions".
        """
        return {'feature': as_dict(self.feature(iid)), 'contributions': as_dict(answered(self.contributions(iid)))}


def answered(contributions):
    """Ordnet Antworten im Thread der Frage zu, auf die sie antworten.

    Beispiel: Die Frage enthält "F1.1". Antwortet der RE im Thread nur mit "ja", bekommt
    auch diese Antwort die Fragen-ID F1.1.

    Args:
        contributions (list[Contribution]): Kommentare des Issues.

    Returns:
        list[Contribution]: Dieselben Kommentare, Antworten ergänzt um die Fragen-ID.
    """
    by_id = {c.id: c for c in contributions}
    return [replace(c, question_ids=list(by_id[c.reply_to].question_ids))
            if c.reply_to in by_id and not c.question_ids else c
            for c in contributions]

"""Der lokale Starter: findet für jedes Feature den nächsten Schritt und führt ihn aus, einen nach dem anderen.

GitHub Actions bekommt zu jedem Label und Kommentar ein Ereignis, ein lokaler Rechner nicht.
Dieses Modul liest deshalb den Stand der Issues: Phase, Kommentare und zugewiesene Person sagen,
was dran ist. Darum geht auch nichts verloren, solange der Rechner aus ist: Der Stand ist danach
noch da.

Zwei Personen können im selben Projekt arbeiten, jede am eigenen Rechner. Ein Starter bearbeitet nur
Issues, die zuerst seiner Person zugewiesen sind. Beispiel: #12 gehört anna, #15 gehört ben. Annas
Rechner führt die Worker von #12 aus, Bens Rechner die von #15.

Was dieser Rechner gestartet hat, steht im lokalen Journal (Tabelle watch_steps). Ein Schritt, der
abgebrochen ist, zum Beispiel beim Ausschalten, geht in seinem alten Worktree weiter.

Welche Worker es gibt, weiß dieses Modul nicht. factory_dispatch.watcher übergibt ihm dafür
Funktionen (due, perform, redo, integrate).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import signal
import threading

import factory_activity as activity

EVERYONE='alle'
MAX_ATTEMPTS=3
RETRY_AFTER=timedelta(minutes=10)
# Nach so vielen Runden jedes Issue neu ansehen, auch wenn die Quelle keine Änderung meldet.
FULL_LOOK=20


# --- Journal ----------------------------------------------------------------
# state: running, done, failed (neuer Versuch nach RETRY_AFTER) oder interrupted (geht sofort weiter)

def prepare(path):
    """Legt die Tabelle watch_steps an, falls sie fehlt.

    Args:
        path (Path): Datenbank des Journals (factory_activity.location).
    """
    with activity.database(path) as con:
        con.execute('''CREATE TABLE IF NOT EXISTS watch_steps (
            iid INTEGER NOT NULL, mode TEXT NOT NULL, event TEXT NOT NULL, state TEXT NOT NULL,
            attempts INTEGER NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY (iid, mode, event))''')


def recover(path):
    """Bereitet das Journal nach einem Neustart vor.

    Was noch als laufend gilt, wurde abgebrochen. Aufgegebene Schritte bekommen neue Versuche.

    Args:
        path (Path): Datenbank des Journals (factory_activity.location).
    """
    prepare(path)
    with activity.database(path) as con:
        con.execute("UPDATE watch_steps SET state='interrupted' WHERE state='running'")
        con.execute("UPDATE watch_steps SET attempts=0 WHERE state IN ('interrupted','failed')")


def state_of(path,iid,mode,event):
    """Liest den Zustand eines Schritts.

    Args:
        path (Path): Datenbank des Journals (factory_activity.location).
        iid (int): Nummer des Feature-Issues.
        mode (str): Art des Schritts, zum Beispiel "analyse".
        event (str | int): Kennung des auslösenden Ereignisses, zum Beispiel eines Labels oder
            Kommentars.

    Returns:
        str | None: running, done, failed oder interrupted; None, wenn es ihn noch nicht gibt.
    """
    with activity.database(path) as con:
        row=con.execute('SELECT state FROM watch_steps WHERE iid=? AND mode=? AND event=?',(iid,mode,str(event))).fetchone()
    return row['state'] if row else None


def begin(path,iid,mode,event):
    """Vermerkt den Beginn eines Schritts und zählt den Versuch mit.

    Args:
        path (Path): Datenbank des Journals (factory_activity.location).
        iid (int): Nummer des Feature-Issues.
        mode (str): Art des Schritts, zum Beispiel "analyse".
        event (str | int): Kennung des auslösenden Ereignisses, zum Beispiel eines Labels oder
            Kommentars.
    """
    with activity.database(path) as con:
        con.execute('''INSERT INTO watch_steps VALUES (?,?,?,'running',1,?)
                       ON CONFLICT(iid,mode,event) DO UPDATE SET state='running',attempts=attempts+1,updated_at=excluded.updated_at''',
                    (iid,mode,str(event),activity.now()))


def end(path,iid,mode,event,state):
    """Vermerkt, wie ein Schritt geendet hat.

    Args:
        path (Path): Datenbank des Journals (factory_activity.location).
        iid (int): Nummer des Feature-Issues.
        mode (str): Art des Schritts, zum Beispiel "analyse".
        event (str | int): Kennung des auslösenden Ereignisses, zum Beispiel eines Labels oder
            Kommentars.
        state (str): Neuer Zustand.
    """
    with activity.database(path) as con:
        con.execute('UPDATE watch_steps SET state=?,updated_at=? WHERE iid=? AND mode=? AND event=?',
                    (state,activity.now(),iid,mode,str(event)))


def unfinished(path,iid):
    """Sucht Schritte eines Issues, die noch zu Ende gebracht werden müssen.

    Args:
        path (Path): Datenbank des Journals (factory_activity.location).
        iid (int): Nummer des Feature-Issues.

    Returns:
        list[dict]: Einträge aus dem Journal, älteste zuerst.
    """
    with activity.database(path) as con:
        rows=con.execute('''SELECT * FROM watch_steps WHERE iid=? AND (state='interrupted' OR state='failed')
                            AND attempts<? ORDER BY rowid''',(iid,MAX_ATTEMPTS)).fetchall()
    return [dict(r) for r in rows]


def must_wait(step):
    """Prüft, ob ein gescheiterter Schritt noch bis zum nächsten Versuch warten muss.

    Args:
        step (dict): Eintrag aus dem Journal.

    Returns:
        bool: True während der Wartezeit RETRY_AFTER.
    """
    age=datetime.now(timezone.utc)-datetime.fromisoformat(step['updated_at'])
    return step['state']=='failed' and step['attempts']>0 and age<RETRY_AFTER


def recorded(path,iid,mode,event,action):
    """Führt einen Schritt aus und hält im Journal fest, wie er endet.

    Args:
        path (Path): Datenbank des Journals (factory_activity.location).
        iid (int): Nummer des Feature-Issues.
        mode (str): Art des Schritts, zum Beispiel "analyse".
        event (str | int): Kennung des auslösenden Ereignisses, zum Beispiel eines Labels oder
            Kommentars.
        action (Callable): Der Schritt; bekommt True, wenn er einen früheren Versuch fortsetzt.

    Returns:
        bool: True bei Erfolg.
    """
    resume=state_of(path,iid,mode,event) in ('interrupted','failed')
    begin(path,iid,mode,event)
    state='interrupted'  # stimmt auch dann, wenn jemand den Starter jetzt beendet
    try:
        ok=action(resume)
        state='done' if ok else 'failed'
        return ok
    except Exception:
        state='failed';raise
    finally:
        end(path,iid,mode,event,state)


# --- Wessen Issue -----------------------------------------------------------

def owner(issue):
    """Liest den Benutzernamen der zuerst zugewiesenen Person.

    Es zählt nur eine Person, damit sich nie zwei Rechner zuständig fühlen.

    Args:
        issue (dict): Das Issue in der gemeinsamen Form der Connectoren.

    Returns:
        str | None: Benutzername oder None.
    """
    people=issue.get('assignees') or []
    return (people[0].get('username') or None) if people else None


def is_mine(issue,person):
    """Prüft, ob dieser Rechner für das Issue zuständig ist; Groß- und Kleinschreibung zählt nicht.

    Args:
        issue (dict): Das Issue in der gemeinsamen Form der Connectoren.
        person (str): Benutzername oder "alle".

    Returns:
        bool: True, wenn das Issue der Person gehört.
    """
    return person==EVERYONE or (owner(issue) or '').casefold()==person.casefold()


def fingerprint(issue):
    """Bildet einen Vergleichswert, der sich ändert, sobald im Issue etwas Wichtiges passiert.

    Args:
        issue (dict): Das Issue in der gemeinsamen Form der Connectoren.

    Returns:
        tuple: Stand, Zahl der Kommentare, Labels und zugewiesene Person.
    """
    return (issue.get('updated_at'),issue.get('user_notes_count'),tuple(sorted(issue.get('labels') or [])),owner(issue))


# --- Die Schleife -----------------------------------------------------------

class Starter:
    """Arbeitet alle Issues einer Person ab.

    Ein Problem mit einem Issue wird gemeldet und hält die anderen nicht auf.
    """

    def __init__(self,path,bot,person,phases,due,perform,redo,integrate=None,say=print):
        """Merkt sich die Funktionen, die der Dispatcher übergibt.

        Args:
            path (Path): Datenbank des Journals (factory_activity.location).
            bot (Connector): Verbindung zur Requirement-Quelle mit den Rechten des Projektbots.
            person (str): Benutzername oder "alle".
            phases (set[str]): Alle RE-Phasenlabels.
            due (Callable): due(iid, issue) nennt den nächsten Schritt oder None; startet nichts.
            perform (Callable): perform(iid, step) führt den Schritt aus; True bei Erfolg.
            redo (Callable): redo(iid, issue, step) holt einen Schritt aus dem Journal nach; None, wenn er
                nicht mehr gebraucht wird.
            integrate (Callable | None): Blick über alle Features; True oder False nach einem Lauf, None,
                wenn keiner nötig war.
            say (Callable): Ausgabe je Zeile; ohne Angabe print.
        """
        self.path,self.bot,self.person,self.phases=path,bot,person,phases
        self.due,self.perform,self.redo,self.integrate=due,perform,redo,integrate
        self.say=say
        self.seen={}            # Issue -> Fingerabdruck, als nichts zu tun war
        self.unassigned=set()   # schon einmal gemeldet
        self.integrated=None    # Fingerabdruck aller Issues beim letzten Blick des Integrators
        self.integrator_failures=0
        self.rounds=0

    def round(self):
        """Sieht sich einmal alle offenen Issues an.

        Returns:
            bool: True, wenn ein Worker gelaufen ist.
        """
        if self.rounds%FULL_LOOK==0:self.seen.clear()
        self.rounds+=1
        issues=[i for i in self.bot.open_issues() if set(i.get('labels') or []) & self.phases]
        worked=False
        for issue in sorted(issues,key=lambda i:int(i['iid'])):
            iid=int(issue['iid'])
            if not is_mine(issue,self.person):
                self.report_unassigned(iid,issue);continue
            if worked:issue=self.bot.show(iid)  # ein Worker kann eine Stunde gebraucht haben; die Liste ist alt
            try:worked=self.one(iid,issue) or worked
            except Exception as error:self.say(f'Issue #{iid}: {error}')
        if self.integrate and not worked:self.look_across(issues)
        return worked

    def one(self,iid,issue):
        """Bearbeitet ein Issue: zuerst Unterbrochenes, sonst den nächsten fälligen Schritt.

        Args:
            iid (int): Nummer des Feature-Issues.
            issue (dict): Das Issue in der gemeinsamen Form der Connectoren.

        Returns:
            bool: True, wenn ein Worker gelaufen ist.
        """
        if issue.get('state')!='opened' or not is_mine(issue,self.person):return False
        pending=unfinished(self.path,iid)
        if pending:
            if any(must_wait(step) for step in pending):return False
            return self.complete(iid,issue,pending)
        if self.seen.get(iid)==fingerprint(issue):return False
        step=self.due(iid,issue)
        if not step or state_of(self.path,iid,step['mode'],step['event']):
            self.seen[iid]=fingerprint(issue);return False
        self.say(f'Issue #{iid}: starte {step["mode"]}.')
        ok=self.perform(iid,step)
        self.say(f'Issue #{iid}: {step["mode"]} '+('beendet.' if ok else f'fehlgeschlagen; neuer Versuch in {RETRY_AFTER.seconds//60} Minuten.'))
        return True

    def complete(self,iid,issue,pending):
        """Bringt unterbrochene oder gescheiterte Schritte eines Issues zu Ende.

        Args:
            iid (int): Nummer des Feature-Issues.
            issue (dict): Das Issue in der gemeinsamen Form der Connectoren.
            pending (list[dict]): Einträge aus unfinished().

        Returns:
            bool: True, wenn ein Worker gelaufen ist.
        """
        worked=False
        for step in pending:
            state=state_of(self.path,iid,step['mode'],step['event'])
            if state not in ('interrupted','failed'):continue  # zusammen mit einem früheren Schritt erledigt
            answer=self.redo(iid,issue,step)
            if answer is None:  # das Issue ist ohne diesen Schritt weitergegangen
                end(self.path,iid,step['mode'],step['event'],'done');continue
            worked=True
            self.say(f'Issue #{iid}: unterbrochenes {step["mode"]} '+('abgeschlossen.' if answer else 'erneut fehlgeschlagen.'))
            if not answer:
                if step['attempts']+1>=MAX_ATTEMPTS:
                    self.say(f'Issue #{iid}: {MAX_ATTEMPTS} Versuche ohne Erfolg; ein Neustart des Starters versucht es wieder.')
                break
            issue=self.bot.show(iid)
        return worked

    def report_unassigned(self,iid,issue):
        """Meldet einmal, dass ein Issue niemandem zugewiesen ist.

        Args:
            iid (int): Nummer des Feature-Issues.
            issue (dict): Das Issue in der gemeinsamen Form der Connectoren.
        """
        if owner(issue):self.unassigned.discard(iid)
        elif iid not in self.unassigned:
            self.unassigned.add(iid)
            self.say(f'Issue #{iid} wartet: Es ist niemandem zugewiesen (Feld „Assignee“).')

    def look_across(self,issues):
        """Lässt den Integrator schauen, aber nur, wenn sich seit dem letzten Mal etwas geändert hat.

        Args:
            issues (list[dict]): Alle offenen Issues mit RE-Phase.
        """
        state=sorted((int(i['iid']),fingerprint(i)) for i in issues)
        if state==self.integrated or self.integrator_failures>=MAX_ATTEMPTS:return
        self.integrated=state
        answer=self.integrate()
        if answer is not None:self.integrator_failures=0 if answer else self.integrator_failures+1


def stop_on_signal():
    """Behandelt das Schließen des Terminals wie Strg+C, damit kein Worker allein weiterläuft."""

    def stop(*_):
        """Beendet das Programm über KeyboardInterrupt.

        Raises:
            KeyboardInterrupt: Immer.
        """
        raise KeyboardInterrupt

    for name in ('SIGTERM','SIGHUP'):
        if hasattr(signal,name):signal.signal(getattr(signal,name),stop)


def forever(starter,interval,health):
    """Wiederholt die Runden ohne Ende; ist die Quelle nicht erreichbar, ist das nur eine Pause.

    Args:
        starter (Starter): Der eingerichtete Starter.
        interval (int): Pause in Sekunden, wenn nichts zu tun war.
        health (Callable): Vermerkt "active" oder "error" im Journal.
    """
    while True:
        try:
            health('active')
            if starter.round():continue
        except Exception as error:
            health('error')
            print(f'Abfrage fehlgeschlagen, neuer Versuch in {interval} Sekunden: {error}',flush=True)
        threading.Event().wait(interval)

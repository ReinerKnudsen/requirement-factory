"""The local starter: finds the next step of each feature and runs it, one after the other.

GitHub Actions gets an event for every label and comment. A local machine gets none, so this
module reads the state of the issues instead: phase, comments and assignee say what is due.
That is also why nothing is lost while the machine is off: the state is still there afterwards.

Two people can work in the same project, each on their own machine: a starter only touches
issues whose first assignee is its person. Example: #12 is assigned to anna, #15 to ben;
Anna's machine runs the workers of #12, Ben's those of #15.

What this machine started is kept in the local journal (table watch_steps). A step that was cut
off, for example because the machine was switched off, is continued in its old worktree.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import signal
import threading

import factory_activity as activity

EVERYONE='alle'
MAX_ATTEMPTS=3
RETRY_AFTER=timedelta(minutes=10)
# Look at every issue again after so many rounds, even if the source reports no change.
FULL_LOOK=20


# --- journal ----------------------------------------------------------------
# state: running, done, failed (tried again after RETRY_AFTER) or interrupted (continued right away)

def prepare(path):
    with activity.database(path) as con:
        con.execute('''CREATE TABLE IF NOT EXISTS watch_steps (
            iid INTEGER NOT NULL, mode TEXT NOT NULL, event TEXT NOT NULL, state TEXT NOT NULL,
            attempts INTEGER NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY (iid, mode, event))''')


def recover(path):
    """After a restart: what was running is cut off, and what had been given up gets a fresh chance."""
    prepare(path)
    with activity.database(path) as con:
        con.execute("UPDATE watch_steps SET state='interrupted' WHERE state='running'")
        con.execute("UPDATE watch_steps SET attempts=0 WHERE state IN ('interrupted','failed')")


def state_of(path,iid,mode,event):
    with activity.database(path) as con:
        row=con.execute('SELECT state FROM watch_steps WHERE iid=? AND mode=? AND event=?',(iid,mode,str(event))).fetchone()
    return row['state'] if row else None


def begin(path,iid,mode,event):
    with activity.database(path) as con:
        con.execute('''INSERT INTO watch_steps VALUES (?,?,?,'running',1,?)
                       ON CONFLICT(iid,mode,event) DO UPDATE SET state='running',attempts=attempts+1,updated_at=excluded.updated_at''',
                    (iid,mode,str(event),activity.now()))


def end(path,iid,mode,event,state):
    with activity.database(path) as con:
        con.execute('UPDATE watch_steps SET state=?,updated_at=? WHERE iid=? AND mode=? AND event=?',
                    (state,activity.now(),iid,mode,str(event)))


def unfinished(path,iid):
    """Steps of this issue that still have to be completed, oldest first."""
    with activity.database(path) as con:
        rows=con.execute('''SELECT * FROM watch_steps WHERE iid=? AND (state='interrupted' OR state='failed')
                            AND attempts<? ORDER BY rowid''',(iid,MAX_ATTEMPTS)).fetchall()
    return [dict(r) for r in rows]


def must_wait(step):
    age=datetime.now(timezone.utc)-datetime.fromisoformat(step['updated_at'])
    return step['state']=='failed' and step['attempts']>0 and age<RETRY_AFTER


def recorded(path,iid,mode,event,action):
    """Run `action(resume)` and keep in the journal how it ended; True if it succeeded."""
    resume=state_of(path,iid,mode,event) in ('interrupted','failed')
    begin(path,iid,mode,event)
    state='interrupted'  # also the truth if a person stops the starter now
    try:
        ok=action(resume)
        state='done' if ok else 'failed'
        return ok
    except Exception:
        state='failed';raise
    finally:
        end(path,iid,mode,event,state)


# --- whose issue ------------------------------------------------------------

def owner(issue):
    """User name of the first assignee, or None. A single name, so two machines never both feel responsible."""
    people=issue.get('assignees') or []
    return (people[0].get('username') or None) if people else None


def is_mine(issue,person):
    return person==EVERYONE or (owner(issue) or '').casefold()==person.casefold()


def fingerprint(issue):
    """Changes whenever something happened in the issue that could make a step due."""
    return (issue.get('updated_at'),issue.get('user_notes_count'),tuple(sorted(issue.get('labels') or [])),owner(issue))


# --- the loop ---------------------------------------------------------------

class Starter:
    """Works through all issues of one person.

    due(iid,issue)   -> {'mode','event',...} of the next step, or None; starts nothing
    perform(iid,step)-> runs that step; True if it succeeded
    redo(iid,issue,step) -> completes a step from the journal; None if it is no longer wanted
    integrate()      -> optional: looks across all features; True/False if it ran, None if not needed

    A problem with one issue is reported and must not stop the work on the others.
    """

    def __init__(self,path,bot,person,phases,due,perform,redo,integrate=None,say=print):
        self.path,self.bot,self.person,self.phases=path,bot,person,phases
        self.due,self.perform,self.redo,self.integrate=due,perform,redo,integrate
        self.say=say
        self.seen={}            # issue -> fingerprint when nothing was due
        self.unassigned=set()   # reported once
        self.integrated=None    # fingerprint of all issues at the last look of the Integrator
        self.integrator_failures=0
        self.rounds=0

    def round(self):
        """One look at all open issues; True if a worker ran."""
        if self.rounds%FULL_LOOK==0:self.seen.clear()
        self.rounds+=1
        issues=[i for i in self.bot.open_issues() if set(i.get('labels') or []) & self.phases]
        worked=False
        for issue in sorted(issues,key=lambda i:int(i['iid'])):
            iid=int(issue['iid'])
            if not is_mine(issue,self.person):
                self.report_unassigned(iid,issue);continue
            if worked:issue=self.bot.show(iid)  # a worker may have needed an hour; the list is old
            try:worked=self.one(iid,issue) or worked
            except Exception as error:self.say(f'Issue #{iid}: {error}')
        if self.integrate and not worked:self.look_across(issues)
        return worked

    def one(self,iid,issue):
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
        worked=False
        for step in pending:
            state=state_of(self.path,iid,step['mode'],step['event'])
            if state not in ('interrupted','failed'):continue  # done together with an earlier one
            answer=self.redo(iid,issue,step)
            if answer is None:  # the issue moved on without it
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
        if owner(issue):self.unassigned.discard(iid)
        elif iid not in self.unassigned:
            self.unassigned.add(iid)
            self.say(f'Issue #{iid} wartet: Es ist niemandem zugewiesen (Feld „Assignee“).')

    def look_across(self,issues):
        state=sorted((int(i['iid']),fingerprint(i)) for i in issues)
        if state==self.integrated or self.integrator_failures>=MAX_ATTEMPTS:return
        self.integrated=state
        answer=self.integrate()
        if answer is not None:self.integrator_failures=0 if answer else self.integrator_failures+1


def stop_on_signal():
    """Closing the terminal ends the starter like Ctrl+C, so that no worker keeps running without it."""
    def stop(*_):raise KeyboardInterrupt
    for name in ('SIGTERM','SIGHUP'):
        if hasattr(signal,name):signal.signal(getattr(signal,name),stop)


def forever(starter,interval,health):
    """Look again and again; a source that cannot be reached is only a pause."""
    while True:
        try:
            health('active')
            if starter.round():continue
        except Exception as error:
            health('error')
            print(f'Abfrage fehlgeschlagen, neuer Versuch in {interval} Sekunden: {error}',flush=True)
        threading.Event().wait(interval)

"""Startet die passende KI ohne einen Menschen an der Tastatur.

Der Dispatcher baut einen Prompt und übergibt ihn über die Standardeingabe. Alles, worin sich
Claude, Codex und Mistral unterscheiden, steht hier (für Mistral Vibe zusätzlich in
factory_vibe.py). Der Rest der Factory muss die Unterschiede nicht kennen.

Drei Arten von Aufrufen:

- command: ein Worker, der in seinem Ordner lesen, schreiben und committen darf
- chat_command: der Chat der Klärungs-UI, der nur lesen darf
- text_command: der Junior Engineer, der nur den Prompt kennt und keine Werkzeuge hat

Beispiel:

    >>> command('claude', Path('/w/prf'), extra_dirs=[Path('/factory')])[:2]
    ['claude', '-p']
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit

ENGINES = ('codex', 'claude', 'mistral')
# Dieses Programm braucht jede KI auf dem Rechner.
PROGRAMS = {'codex': 'codex', 'claude': 'claude', 'mistral': 'vibe'}

# An diesen Variablen erkennt ein Programm, dass es schon in einer eigenen Sitzung läuft. Ein
# Worker, der aus so einer Sitzung startet, darf sich nicht für eine Untersitzung halten.
SESSION_MARKERS = ('CODEX_THREAD_ID', 'CODEX_TURN_ID', 'CLAUDECODE', 'CLAUDE_CODE_ENTRYPOINT')

# Zugangsdaten, die die KIs lesen. In GitHub Actions kommt ein fehlendes Secret als leerer Text
# an; ein leerer ANTHROPIC_API_KEY würde ein gültiges CLAUDE_CODE_OAUTH_TOKEN verdecken.
CREDENTIALS = ('ANTHROPIC_API_KEY', 'CLAUDE_CODE_OAUTH_TOKEN', 'CODEX_API_KEY', 'OPENAI_API_KEY', 'MISTRAL_API_KEY')


def checked(engine):
    """Prüft den Namen der KI.

    Args:
        engine (str): KI, die arbeitet: "codex", "claude" oder "mistral".

    Returns:
        str: Der unveränderte Name.

    Raises:
        ValueError: Wenn die KI unbekannt ist.
    """
    if engine not in ENGINES:
        raise ValueError(f'Unbekannte Engine {engine}; erlaubt sind {", ".join(ENGINES)}.')
    return engine


# Hier antwortet die API einer Quelle, falls das nicht der Server ihrer Webseite ist.
API_HOSTS = {'github.com': 'api.github.com', 'linear.app': 'api.linear.app'}


def hosts_of(*urls):
    """Ermittelt die Server, die ein Worker braucht: die der Quelle und des Git-Remotes.

    Beispiel: 'https://gitlab.example.org/team/shop' ergibt ['gitlab.example.org'].

    Args:
        *urls (str): Adressen von Quelle und Remote.

    Returns:
        list[str]: Servernamen, sortiert.
    """
    hosts = {urlsplit(url).hostname for url in urls} - {None}
    return sorted(hosts | {API_HOSTS[host] for host in hosts if host in API_HOSTS})


def git_folders(folder):
    """Findet die beiden .git-Ordner eines Worktrees; in einem einfachen Checkout sind sie gleich.

    Args:
        folder (Path): Arbeitsordner des Workers.

    Returns:
        tuple[Path, Path]: Gemeinsamer Ordner aller Worktrees und Ordner dieses Worktrees.
    """
    found = subprocess.check_output(['git', '-C', str(folder), 'rev-parse', '--path-format=absolute',
                                     '--git-common-dir', '--git-dir'], text=True).splitlines()
    return Path(found[0]).resolve(), Path(found[1]).resolve()


def codex_access(folder, hosts):
    """Baut die Einstellungen, die festlegen, was ein Codex-Worker darf.

    Ohne sie sperrt Codex das Netz und schreibt nicht in .git; ein Worker könnte dann weder sein
    Issue lesen noch committen. Erlaubt sind der Worktree, Git-Commits und die Server aus hosts.
    Kundendaten können so nirgendwo anders hin. Ausnahmen auf Nachfrage gibt es nicht, weil niemand
    da ist, der entscheiden könnte.

    Args:
        folder (Path): Arbeitsordner des Workers.
        hosts (Iterable[str]): Server, die der Worker erreichen darf.

    Returns:
        list[str]: Argumente der Form -c name=wert.
    """
    shared, own = git_folders(folder)
    rules = {str(shared): 'write', str(own): 'write'}
    # Wer diese Dateien ändert, bestimmt, welche Programme Git später außerhalb der Sandbox ausführt.
    for path in (shared / 'hooks', shared / 'config', own / 'commondir', own / 'gitdir'):
        if path.exists():
            rules[str(path)] = 'read'
    profile = 'permissions.factory'
    settings = {
        'default_permissions': '"factory"',
        'approval_policy': '"never"',
        'web_search': '"disabled"',
        'features.network_proxy': 'true',
        f'{profile}.extends': '":workspace"',
        f'{profile}.filesystem': toml_table(rules),
        f'{profile}.network.enabled': 'true',
        # Ein Firmenserver hat oft eine interne Adresse; die Grenze bleibt die Liste der Server.
        f'{profile}.network.allow_local_binding': 'true',
        f'{profile}.network.domains': toml_table({host: 'allow' for host in hosts}),
    }
    return [part for name, value in settings.items() for part in ('-c', f'{name}={value}')]


def toml_table(values):
    """Schreibt ein Dictionary als einzeilige TOML-Tabelle.

    Beispiel: {"a": "write"} ergibt '{"a"="write"}'.

    Args:
        values (dict): Schlüssel und Werte.

    Returns:
        str: Die Tabelle.
    """
    quoted = (f'{json.dumps(k, ensure_ascii=False)}={json.dumps(v, ensure_ascii=False)}' for k, v in values.items())
    return '{' + ','.join(quoted) + '}'


def model_options(engine, choice):
    """Bildet die Argumente für Modell und Aufwand (für Codex und Claude).

    Args:
        engine (str): KI, die arbeitet: "codex", "claude" oder "mistral".
        choice (factory_models.Choice | None): Modell und Aufwand; None nimmt die Voreinstellung der KI.

    Returns:
        list[str]: Argumente; leer, wenn nichts gewählt ist.
    """
    if choice is None:
        return []
    if checked(engine) == 'codex':
        return ['--model', choice.model, '-c', f'model_reasoning_effort="{choice.effort}"']
    # Claude Code wechselt von selbst zum Ersatzmodell, wenn das Modell überlastet oder nicht mehr da ist.
    fallback = ['--fallback-model', choice.fallback] if choice.fallback else []
    return ['--model', choice.model, '--effort', choice.effort, *fallback]


# Mistral Vibe hat kein eigenes Suchwerkzeug; damit darf sich ein Worker auch umsehen.
# Vibe prüft die Argumente: keine Datei außerhalb des Ordners, kein find -delete oder -exec, kein grep -r.
MISTRAL_SEARCH = ('ls', 'cat', 'grep', 'head', 'wc', 'find')
# Denkstufen, die Mistral kennt: Large 4 nimmt low, medium und high; Small 4 nur high.
MISTRAL_EFFORTS = {'xhigh': 'high', 'max': 'high'}


def mistral(kind, choice, tools=(), commands=(), extra_dirs=(), trust=False, session=None):
    """Bildet die Befehlszeile für factory_vibe.py, die Hülle um Mistral Vibe.

    Args:
        kind (str): Art der Arbeit: "worker", "chat" oder "text".
        choice (factory_models.Choice | None): Modell und Aufwand; None nimmt die Voreinstellung der KI.
        tools (Iterable[str]): Erlaubte Werkzeuge; ohne Angabe keines.
        commands (Iterable[str]): Programme, die die Shell ausführen darf.
        extra_dirs (Iterable[Path]): Weitere Ordner, auf die der Worker zugreifen darf.
        trust (bool): True lässt Vibe die Regeln des Projekts (AGENTS.md) lesen.
        session (str | None): Kennung eines Gesprächs, das fortgesetzt wird.

    Returns:
        list[str]: Programm mit Argumenten.
    """
    args = [sys.executable, str(Path(__file__).with_name('factory_vibe.py')), '--kind', kind]
    if choice:
        args += ['--model', choice.model, '--thinking', MISTRAL_EFFORTS.get(choice.effort, choice.effort)]
    if commands:
        args += ['--commands', ','.join(commands)]
    if tools:
        args += ['--tools', ','.join(tools)]
    for directory in extra_dirs:
        args += ['--add-dir', str(directory)]
    if trust:
        args.append('--trust')
    if session:
        args += ['--resume', session]
    return args


def command(engine, folder, extra_dirs=(), hosts=(), choice=None):
    """Bildet die Befehlszeile für einen Worker, der in seinem Ordner arbeitet.

    Args:
        engine (str): KI, die arbeitet: "codex", "claude" oder "mistral".
        folder (Path): Arbeitsordner des Workers.
        extra_dirs (Iterable[Path]): Weitere Ordner, auf die der Worker zugreifen darf.
        hosts (Iterable[str]): Server, die der Worker erreichen darf.
        choice (factory_models.Choice | None): Modell und Aufwand; None nimmt die Voreinstellung der KI.

    Returns:
        list[str]: Programm mit Argumenten; der Prompt kommt über die Standardeingabe.
    """
    if checked(engine) == 'codex':
        return ['codex', 'exec', *model_options(engine, choice), *codex_access(folder, hosts), '--cd', str(folder), '--json', '-']
    if engine == 'mistral':
        # Wie bei Claude: Änderungen im Worktree, Shell für Bothelfer, Git und zum Umsehen.
        return mistral('worker', choice, tools=('read_file', 'write_file', 'edit', 'bash'),
                       commands=('python3', 'git', *MISTRAL_SEARCH), extra_dirs=extra_dirs, trust=True)
    # Claude: Änderungen im Worktree sind erlaubt, die Shell nur für den Bothelfer (python3) und Git.
    # Alles andere wird abgelehnt, weil niemand da ist, der es freigeben könnte.
    args = ['claude', '-p', '--output-format', 'stream-json', '--verbose',
            '--permission-mode', 'acceptEdits',
            '--allowedTools', 'Bash(python3:*)', 'Bash(git:*)']
    args += model_options(engine, choice)
    for directory in extra_dirs:
        args += ['--add-dir', str(directory)]
    return args


def chat_command(engine, session=None, choice=None):
    """Bildet die Befehlszeile für eine Antwort aus den Dateien im aktuellen Ordner, ohne etwas zu ändern.

    Der Prompt kommt über die Standardeingabe, die Antwort als JSON-Zeilen.

    Args:
        engine (str): KI, die arbeitet: "codex", "claude" oder "mistral".
        session (str | None): Kennung eines Gesprächs, das fortgesetzt wird.
        choice (factory_models.Choice | None): Modell und Aufwand; None nimmt die Voreinstellung der KI.

    Returns:
        list[str]: Programm mit Argumenten.
    """
    if checked(engine) == 'codex':
        resume = ['resume', session] if session else []
        return ['codex', 'exec', *model_options(engine, choice), '--sandbox', 'read-only', '--skip-git-repo-check',
                '--json', *resume, '-']
    if engine == 'mistral':
        return mistral('chat', choice, tools=('read_file', 'bash'), commands=MISTRAL_SEARCH, session=session)
    # Eingeschränkt: keine Shell, kein Web, keine Einstellungen oder Hooks, keine Datei außerhalb des Ordners.
    resume = ['--resume', session] if session else []
    return ['claude', '-p', '--output-format', 'stream-json', '--verbose', '--include-partial-messages',
            '--restricted', '--strict-mcp-config', '--disable-slash-commands', *model_options(engine, choice),
            '--tools', 'Read,Grep,Glob', *resume]


def text_command(engine, choice=None):
    """Bildet die Befehlszeile für eine Antwort allein aus dem Prompt.

    Keine Dateien, keine Shell, keine Werkzeuge, kein Gedächtnis. Die Optionen für Codex erklärt
    junior-review.md.

    Args:
        engine (str): KI, die arbeitet: "codex", "claude" oder "mistral".
        choice (factory_models.Choice | None): Modell und Aufwand; None nimmt die Voreinstellung der KI.

    Returns:
        list[str]: Programm mit Argumenten.
    """
    if checked(engine) == 'codex':
        off = ('agents.enabled', 'features.code_mode_host', 'memories.use_memories', 'memories.generate_memories',
               'features.memories', 'features.shell_tool', 'features.apps', 'features.plugins',
               'features.request_permissions_tool')
        settings = [part for name in off for part in ('-c', f'{name}=false')]
        return ['codex', '--sandbox', 'read-only', '--ask-for-approval', 'never', *settings,
                'exec', *model_options(engine, choice), '--ephemeral', '--skip-git-repo-check', '--json', '-']
    if engine == 'mistral':
        return mistral('text', choice)
    return ['claude', '-p', '--output-format', 'stream-json', '--verbose', '--restricted', '--strict-mcp-config',
            '--disable-slash-commands', '--no-session-persistence', *model_options(engine, choice), '--tools', '']


def environment(base):
    """Kopiert die Umgebungsvariablen ohne Sitzungskennzeichen und ohne leere Zugangsdaten.

    Args:
        base (Mapping[str, str]): Ausgangswerte, meist os.environ.

    Returns:
        dict[str, str]: Die bereinigte Kopie.
    """
    env = {key: value for key, value in base.items() if key not in SESSION_MARKERS}
    for key in CREDENTIALS:
        if key in env and not env[key].strip():
            del env[key]
    return env


def branch_prefix(engine):
    """Anfang der Branch-Namen des Analysten, zum Beispiel "codex/re-feature-".

    Args:
        engine (str): KI, die arbeitet: "codex", "claude" oder "mistral".

    Returns:
        str: Der Namensanfang ohne Issue-Nummer.
    """
    return f'{checked(engine)}/re-feature-'


def design_prefix(engine):
    """Anfang der Branch-Namen des Requirements Designers, zum Beispiel "claude/re-design-".

    Args:
        engine (str): KI, die arbeitet: "codex", "claude" oder "mistral".

    Returns:
        str: Der Namensanfang ohne Issue-Nummer.
    """
    return f'{checked(engine)}/re-design-'


def ui_prefix(engine):
    """Anfang der Branch-Namen des UI-Designers, zum Beispiel "claude/re-ui-".

    Args:
        engine (str): KI, die arbeitet: "codex", "claude" oder "mistral".

    Returns:
        str: Der Namensanfang ohne Issue-Nummer.
    """
    return f'{checked(engine)}/re-ui-'

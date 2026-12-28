"""Which AI runs a worker, and how it is started without a person at the keyboard.

The dispatcher builds one prompt and hands it to an engine on stdin. Everything that
differs between Claude, Codex and Mistral lives here
(Mistral Vibe additionally has its wrapper, factory_vibe.py), so the rest of the factory stays the same.

Example:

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
# The program each engine needs on the computer.
PROGRAMS = {'codex': 'codex', 'claude': 'claude', 'mistral': 'vibe'}

# Variables that tell a CLI it already runs inside a session of itself. A worker
# started from such a session must not think it is a nested sub-session.
SESSION_MARKERS = ('CODEX_THREAD_ID', 'CODEX_TURN_ID', 'CLAUDECODE', 'CLAUDE_CODE_ENTRYPOINT')

# Credentials each engine reads. In GitHub Actions an unset secret arrives as an empty
# string; an empty ANTHROPIC_API_KEY would hide a valid CLAUDE_CODE_OAUTH_TOKEN.
CREDENTIALS = ('ANTHROPIC_API_KEY', 'CLAUDE_CODE_OAUTH_TOKEN', 'CODEX_API_KEY', 'OPENAI_API_KEY', 'MISTRAL_API_KEY')


def checked(engine):
    if engine not in ENGINES:
        raise ValueError(f'Unbekannte Engine {engine}; erlaubt sind {", ".join(ENGINES)}.')
    return engine


# Where a source answers its API, if that is not the host of its web page.
API_HOSTS = {'github.com': 'api.github.com', 'linear.app': 'api.linear.app'}


def hosts_of(*urls):
    """The servers a worker needs: those of the source and of the git remote.

    Example: 'https://gitlab.example.org/team/shop' -> ['gitlab.example.org']
    """
    hosts = {urlsplit(url).hostname for url in urls} - {None}
    return sorted(hosts | {API_HOSTS[host] for host in hosts if host in API_HOSTS})


def git_folders(folder):
    """(.git folder shared by all worktrees, the one of this worktree); equal in a plain checkout."""
    found = subprocess.check_output(['git', '-C', str(folder), 'rev-parse', '--path-format=absolute',
                                     '--git-common-dir', '--git-dir'], text=True).splitlines()
    return Path(found[0]).resolve(), Path(found[1]).resolve()


def codex_access(folder, hosts):
    """Codex settings for an unattended worker: what it may write and which servers it may reach.

    Without them Codex keeps the network off and .git read-only, so a worker could neither read
    its issue nor commit. Allowed are the worktree, git commits and `hosts`; customer data cannot
    go anywhere else. Nothing leaves the sandbox on request, because nobody is there to decide.
    """
    shared, own = git_folders(folder)
    rules = {str(shared): 'write', str(own): 'write'}
    # Whoever changes these decides which programs git runs later, outside the sandbox.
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
        # A company server often has an internal address; the list of hosts stays the limit.
        f'{profile}.network.allow_local_binding': 'true',
        f'{profile}.network.domains': toml_table({host: 'allow' for host in hosts}),
    }
    return [part for name, value in settings.items() for part in ('-c', f'{name}={value}')]


def toml_table(values):
    quoted = (f'{json.dumps(k, ensure_ascii=False)}={json.dumps(v, ensure_ascii=False)}' for k, v in values.items())
    return '{' + ','.join(quoted) + '}'


def model_options(engine, choice):
    """The options that select model and effort; none without a choice (factory_models.Choice)."""
    if choice is None:
        return []
    if checked(engine) == 'codex':
        return ['--model', choice.model, '-c', f'model_reasoning_effort="{choice.effort}"']
    # Claude Code changes to the fallback by itself if the model is overloaded or gone.
    fallback = ['--fallback-model', choice.fallback] if choice.fallback else []
    return ['--model', choice.model, '--effort', choice.effort, *fallback]


# Mistral Vibe has no search tool of its own, so a worker may also look around with these.
# Vibe checks their arguments: no file outside the folder, no find -delete or -exec, no grep -r.
MISTRAL_SEARCH = ('ls', 'cat', 'grep', 'head', 'wc', 'find')
# Thinking levels Mistral knows: Large 4 takes low, medium, high; Small 4 only high.
MISTRAL_EFFORTS = {'xhigh': 'high', 'max': 'high'}


def mistral(kind, choice, tools=(), commands=(), extra_dirs=(), trust=False, session=None):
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
    """The command line that runs one worker in `folder` and reads its prompt from stdin."""
    if checked(engine) == 'codex':
        return ['codex', 'exec', *model_options(engine, choice), *codex_access(folder, hosts), '--cd', str(folder), '--json', '-']
    if engine == 'mistral':
        # Like Claude: edits inside the worktree, shell for the bot helper, git and looking around.
        return mistral('worker', choice, tools=('read_file', 'write_file', 'edit', 'bash'),
                       commands=('python3', 'git', *MISTRAL_SEARCH), extra_dirs=extra_dirs, trust=True)
    # Claude: edits inside the worktree are allowed, shell use only for the bot helper
    # (python3) and git. Every other tool request is refused, nobody is there to approve it.
    args = ['claude', '-p', '--output-format', 'stream-json', '--verbose',
            '--permission-mode', 'acceptEdits',
            '--allowedTools', 'Bash(python3:*)', 'Bash(git:*)']
    args += model_options(engine, choice)
    for directory in extra_dirs:
        args += ['--add-dir', str(directory)]
    return args


def chat_command(engine, session=None, choice=None):
    """The command line that answers one question from the files in the current folder, without changing anything.

    The prompt comes from stdin, the answer leaves as JSON lines. `session` continues a conversation.
    """
    if checked(engine) == 'codex':
        resume = ['resume', session] if session else []
        return ['codex', 'exec', *model_options(engine, choice), '--sandbox', 'read-only', '--skip-git-repo-check',
                '--json', *resume, '-']
    if engine == 'mistral':
        return mistral('chat', choice, tools=('read_file', 'bash'), commands=MISTRAL_SEARCH, session=session)
    # Restricted: no shell, no web, no settings or hooks, and no file outside the current folder.
    resume = ['--resume', session] if session else []
    return ['claude', '-p', '--output-format', 'stream-json', '--verbose', '--include-partial-messages',
            '--restricted', '--strict-mcp-config', '--disable-slash-commands', *model_options(engine, choice),
            '--tools', 'Read,Grep,Glob', *resume]


def text_command(engine, choice=None):
    """The command line that answers from the prompt alone: no files, no shell, no tools, no memory.

    The options for Codex are explained in junior-review.md.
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
    """A copy of `base` without session markers and without empty credentials."""
    env = {key: value for key, value in base.items() if key not in SESSION_MARKERS}
    for key in CREDENTIALS:
        if key in env and not env[key].strip():
            del env[key]
    return env


def branch_prefix(engine):
    """Codex branches keep their old name, so running projects see no change."""
    return f'{checked(engine)}/re-feature-'


def design_prefix(engine):
    """Branches of the Requirements Designer, e.g. claude/re-design-12-<event>."""
    return f'{checked(engine)}/re-design-'


def ui_prefix(engine):
    """Branches of the UI-Designer, e.g. claude/re-ui-12-<event>."""
    return f'{checked(engine)}/re-ui-'

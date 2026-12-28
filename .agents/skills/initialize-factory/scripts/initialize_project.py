#!/usr/bin/env python3
"""Bindet ein Fachprojekt an die Factory: legt die nötigen Dateien an, ohne Vorhandenes zu ändern.

Ablauf in zwei Schritten:

1. plan() rechnet aus, welche Dateien neu entstehen (changes), welche schon passen (preserved)
   und wo etwas Vorhandenes im Weg steht (conflicts). Dabei wird nichts geschrieben.
2. apply() schreibt die geplanten Dateien, aber nur mit --apply und nur ohne Konflikte.

Angelegt werden unter anderem factory.md (Bindung an eine feste Factory-Version),
factory-source.json (Quelle), Abschnitte in AGENTS.md und CLAUDE.md, die Feature-Vorlage,
der Ordner ui-design/ und für GitHub der Actions-Workflow.
"""
from __future__ import annotations

import argparse
import json
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

BEGIN = '<!-- requirement-factory:start -->'
END = '<!-- requirement-factory:end -->'
BLOCK = f'''{BEGIN}
## Requirement Factory

Bei „Initialisiere die Factory“ den verfügbaren Skill `initialize-factory` nutzen.
Für Requirements-Arbeit zuerst `factory.md` lesen und die dort gebundene
Methodenversion verwenden. Fachwissen bleibt in diesem Projekt. Der konkrete
Auftrag benennt Issue und erlaubte Änderungen; die Initialisierung startet
weder Featureanalyse noch weitere Worker oder Implementierung.
{END}
'''
CLAUDE_FILE = 'CLAUDE.md'
CLAUDE_IMPORT = '@AGENTS.md'
CLAUDE_BLOCK = f'''{BEGIN}
## Requirement Factory

Claude Code liest von sich aus nur `CLAUDE.md`. Die folgende Zeile bindet
`AGENTS.md` mit dem Factory-Einstieg ein, damit er nur dort gepflegt wird.

{CLAUDE_IMPORT}
{END}
'''


def git(root: Path, *args: str) -> str:
    """Führt einen Git-Befehl aus und liefert seine Ausgabe.

    Args:
        root (Path): Ordner des Repositorys.
        *args (str): Git-Befehl mit Argumenten.

    Returns:
        str: Ausgabe ohne Leerraum am Rand.

    Raises:
        CalledProcessError: Wenn Git einen Fehler meldet.
    """
    return subprocess.check_output(
        ['git', '-C', str(root), *args], text=True, stderr=subprocess.PIPE
    ).strip()


def checked_url(value: str) -> str:
    """Prüft eine Projekt-URL.

    Args:
        value (str): Eingegebene URL.

    Returns:
        str: Die URL ohne Schrägstrich am Ende.

    Raises:
        ValueError: Wenn sie unvollständig ist oder Zugangsdaten, Query oder Fragment enthält.
    """
    parsed = urlsplit(value)
    if parsed.scheme not in ('https', 'http', 'ssh') or not parsed.hostname:
        raise ValueError('Projekt-URL muss eine vollständige URL der Requirement-Quelle sein.')
    if parsed.password or (parsed.username and parsed.scheme != 'ssh'):
        raise ValueError('Keine Zugangsdaten in der Projekt-URL hinterlegen.')
    if parsed.query or parsed.fragment:
        raise ValueError('Projekt-URL ohne Query oder Fragment angeben.')
    return value.rstrip('/')


def cell(value: str) -> str:
    """Macht einen Wert tauglich für eine Zelle einer Markdown-Tabelle.

    Args:
        value (str): Beliebiger Wert.

    Returns:
        str: Einzeiliger Text mit maskierten senkrechten Strichen.
    """
    return str(value).replace('|', r'\|').replace('\n', ' ').replace('\r', ' ')


def table_value(text: str, key: str) -> str | None:
    """Liest den Wert einer Zeile aus einer Markdown-Tabelle mit den Spalten Schlüssel und Wert.

    Beispiel: "| Feature-Vorlage | a.md | |" liefert für "Feature-Vorlage" den Wert "a.md".

    Args:
        text (str): Markdown-Text.
        key (str): Inhalt der ersten Spalte.

    Returns:
        str | None: Inhalt der zweiten Spalte oder None.
    """
    for line in text.splitlines():
        columns = line.split('|')
        if len(columns) >= 4 and columns[1].strip() == key:
            return columns[2].strip()
    return None


def source_url(text: str) -> str | None:
    """Liest die URL der Quelle aus factory.md.

    Neuere Dateien nennen die Zeile "Requirement-Quelle", ältere "GitLab-Arbeitsprojekt".

    Args:
        text (str): Inhalt von factory.md.

    Returns:
        str | None: Die URL oder None.
    """
    return table_value(text, 'Requirement-Quelle') or table_value(text, 'GitLab-Arbeitsprojekt')


def safe_target(root: Path, relative: str) -> Path:
    """Prüft, dass ein Zielpfad eine normale Datei im Projekt ist oder werden kann.

    Args:
        root (Path): Wurzelordner des Fachprojekts.
        relative (str): Pfad innerhalb des Projekts.

    Returns:
        Path: Der vollständige Pfad.

    Raises:
        ValueError: Wenn der Pfad über einen symbolischen Link führt oder keine Datei ist.
    """
    target = root / relative
    for part in (target, *target.parents):
        if part == root:
            break
        if part.is_symlink():
            raise ValueError(f'Zielpfad enthält einen symbolischen Link: {relative}')
    if target.exists() and not target.is_file():
        raise ValueError(f'Ziel ist keine reguläre Datei: {relative}')
    return target


ANALYST_SCRIPTS = Path(__file__).resolve().parents[2] / 'use-analyst' / 'scripts'
GITHUB_TEMPLATE = '.github/ISSUE_TEMPLATE/feature.md'
GITHUB_WORKFLOW = '.github/workflows/re-analyst.yml'
WORKFLOW_TEMPLATE = 'templates/github-re-analyst.yml'


def workflow_text(factory: Path, commit: str, token: str) -> str | None:
    """Erzeugt den Actions-Workflow, der den Analysten bei RE-Eingang startet.

    Args:
        factory (Path): Lokaler Checkout des Factory-Repositorys.
        commit (str): Factory-Commit, aus dem Vorlagen gelesen werden.
        token (str): Name der Token-Variablen, nicht ihr Wert.

    Returns:
        str | None: Inhalt der Workflow-Datei oder None, wenn diese Factory-Version keinen hat.
    """
    if not git(factory, 'ls-tree', '--name-only', commit, '--', WORKFLOW_TEMPLATE):
        return None
    text = git(factory, 'show', f'{commit}:{WORKFLOW_TEMPLATE}')
    return text.replace('__SECRET__', secret_name(token)).replace('__TOKEN_VAR__', token) + '\n'


def secret_name(token: str) -> str:
    """Bildet den Namen des GitHub-Secrets.

    GitHub verbietet Secret-Namen, die mit GITHUB_ beginnen. Deshalb bekommt jeder den Vorsatz FACTORY_.

    Args:
        token (str): Name der Token-Variablen.

    Returns:
        str: Zum Beispiel "FACTORY_GITHUB_ANALYST_TOKEN".
    """
    return f'FACTORY_{token}'


def source_config():
    """Lädt factory_source.config aus dem Nachbar-Skill use-analyst.

    Beide Skills liegen im Repository und nach der Installation nebeneinander.

    Returns:
        ModuleType: Das Modul config.
    """
    if str(ANALYST_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(ANALYST_SCRIPTS))
    from factory_source import config
    return config


def plan_source(project: Path, url: str, template: str, changes: dict, preserved: list, conflicts: list,
                connector: str | None = None, engine: str | None = None, workflow=None) -> None:
    """Plant factory-source.json, .env.analyst.example, den Eintrag in .gitignore und die GitHub-Dateien.

    Vorhandene Dateien bleiben erhalten; eine abweichende Quellenbindung wird als Konflikt gemeldet.

    Args:
        project (Path): Wurzelordner des Fachprojekts.
        url (str): URL der Quelle.
        template (str): Text der Feature-Vorlage.
        changes (dict[str, str]): Sammelt geplante Dateien: Pfad und neuer Inhalt. Wird hier ergänzt.
        preserved (list[str]): Sammelt Dateien, die unverändert bleiben. Wird hier ergänzt.
        conflicts (list[str]): Sammelt Hindernisse in Worten. Wird hier ergänzt.
        connector (str | None): Art der Quelle; None leitet sie aus der URL ab.
        engine (str | None): Gewünschte KI; None nimmt die Voreinstellung.
        workflow (Callable | None): Liefert zum Namen der Token-Variablen den Text des Workflows.

    Raises:
        ValueError: Wenn die Angaben zur Quelle nicht gültig sind.
    """
    config = source_config()
    connector = connector or config.guess_connector(url)
    repository = None
    if connector == 'linear':
        repository = git(project, 'remote', 'get-url', 'origin')
        if '://' in repository:
            checked_url(repository)
    try:
        wanted = config.build(url, connector, repository, engine or config.DEFAULT_ENGINE)
    except Exception as error:  # AccessError aus dem Paket des Analysten
        raise ValueError(str(error)) from None
    target = safe_target(project, config.CONFIG_NAME)
    if target.exists():
        try:
            current = config.parse(target.read_text(encoding='utf-8'))
        except Exception:
            current = None
        if current is None or (current.connector, current.url) != (wanted.connector, wanted.url) \
                or (engine and current.engine != engine):
            conflicts.append(f'{config.CONFIG_NAME}: vorhandene Quellenbindung zuerst prüfen')
        else:
            preserved.append(config.CONFIG_NAME)
        token = current.token if current else wanted.token
    else:
        changes[config.CONFIG_NAME] = wanted.to_json()
        token = wanted.token
    example = safe_target(project, '.env.analyst.example')
    if example.exists():
        preserved.append('.env.analyst.example')
    else:
        changes['.env.analyst.example'] = ('# Als .env.analyst kopieren, Token eintragen, dann: chmod 600 .env.analyst\n'
                                           '# .env.analyst niemals committen; diese Beispieldatei enthält keinen Wert.\n'
                                           f'{token}=\n')
    ignore = safe_target(project, '.gitignore')
    # .gitignore nur um eine Zeile ergänzen, damit der Token nie im Repository landet.
    existing = ignore.read_text() if ignore.exists() else ''
    if '.env.analyst' in (line.strip() for line in existing.splitlines()):
        preserved.append('.gitignore')
    else:
        changes['.gitignore'] = existing + ('' if not existing or existing.endswith('\n') else '\n') + '.env.analyst\n'
    if connector == 'github':
        issue_template = safe_target(project, GITHUB_TEMPLATE)
        if issue_template.exists():
            preserved.append(GITHUB_TEMPLATE)
        else:
            changes[GITHUB_TEMPLATE] = ('---\nname: Feature\nabout: Neues Feature kurz beschreiben, den Rest klärt der Analyst im Dialog\n'
                                        'labels: []\n---\n\n' + template)
        text = workflow(token) if workflow else None
        if text:
            target = safe_target(project, GITHUB_WORKFLOW)
            if target.exists():
                preserved.append(GITHUB_WORKFLOW)
            else:
                changes[GITHUB_WORKFLOW] = text


def plan_claude_entry(project: Path, changes: dict, preserved: list, conflicts: list) -> None:
    """Plant den Eintrag in CLAUDE.md, über den Claude Code die Regeln aus AGENTS.md findet.

    Claude Code liest CLAUDE.md, nicht AGENTS.md. Der Eintrag ist unabhängig von der gewählten KI,
    weil Menschen das Projekt mit beiden Werkzeugen öffnen können. Eine vorhandene CLAUDE.md behält
    ihren Inhalt; es kommt nur ein markierter Abschnitt dazu.

    Args:
        project (Path): Wurzelordner des Fachprojekts.
        changes (dict[str, str]): Sammelt geplante Dateien: Pfad und neuer Inhalt. Wird hier ergänzt.
        preserved (list[str]): Sammelt Dateien, die unverändert bleiben. Wird hier ergänzt.
        conflicts (list[str]): Sammelt Hindernisse in Worten. Wird hier ergänzt.
    """
    link = project / CLAUDE_FILE
    if link.is_symlink():
        if link.resolve() == (project / 'AGENTS.md').resolve():
            preserved.append(CLAUDE_FILE)  # CLAUDE.md ist bereits AGENTS.md, es fehlt nichts
        else:
            conflicts.append('CLAUDE.md: symbolischer Link, der nicht auf AGENTS.md zeigt; zuerst prüfen')
        return
    target = safe_target(project, CLAUDE_FILE)
    existing = target.read_text() if target.exists() else ''
    if CLAUDE_IMPORT in (line.strip() for line in existing.splitlines()):
        preserved.append(CLAUDE_FILE)
    elif BEGIN in existing or END in existing:
        conflicts.append('CLAUDE.md: vorhandenen Factory-Abschnitt ohne @AGENTS.md zuerst abgleichen')
    else:
        changes[CLAUDE_FILE] = existing.rstrip() + ('\n\n' if existing.strip() else '') + CLAUDE_BLOCK


UI_FILES = ('README.md', 'vorlagen/README.md', 'entwuerfe/README.md')


def plan_ui_workspace(project: Path, factory: Path, commit: str,
                      config: str, changes: dict, preserved: list) -> None:
    """Plant fehlende Dateien des Ordners ui-design/; vorhandenes Material bleibt unberührt.

    Args:
        project (Path): Wurzelordner des Fachprojekts.
        factory (Path): Lokaler Checkout des Factory-Repositorys.
        commit (str): Factory-Commit, aus dem Vorlagen gelesen werden.
        config (str): Inhalt von factory.md; darin kann ein anderer Ordner festgelegt sein.
        changes (dict[str, str]): Sammelt geplante Dateien: Pfad und neuer Inhalt. Wird hier ergänzt.
        preserved (list[str]): Sammelt Dateien, die unverändert bleiben. Wird hier ergänzt.

    Raises:
        ValueError: Wenn der Ordner außerhalb des Projekts liegt oder die Vorlage unvollständig ist.
    """
    prefix = 'templates/ui-design/'
    available = git(factory, 'ls-tree', '-r', '--name-only', commit, '--', prefix).splitlines()
    if not available:
        return  # Ältere gebundene Versionen kennen keinen UI-Arbeitsbereich.
    raw = table_value(config, 'UI-Design-Arbeitsverzeichnis')
    directory = raw.strip() if raw else 'ui-design/'
    root = Path(directory)
    if root.is_absolute() or '..' in root.parts or not root.parts or any(part.startswith('.') for part in root.parts):
        raise ValueError('UI-Arbeitsverzeichnis muss ein relativer Projektpfad sein.')
    for name in UI_FILES:
        source = prefix + name
        if source not in available:
            raise ValueError('UI-Arbeitsbereichsvorlage ist unvollständig.')
        relative = (root / name).as_posix()
        target = safe_target(project, relative)
        if target.exists():
            preserved.append(relative)
        else:
            changes[relative] = git(factory, 'show', f'{commit}:{source}') + '\n'


def plan(project: Path, factory: Path, revision: str, url: str, context: dict, connector: str | None = None,
         engine: str | None = None) -> dict:
    """Rechnet die gesamte Einrichtung aus, ohne etwas zu schreiben.

    Args:
        project (Path): Wurzelordner des Fachprojekts.
        factory (Path): Lokaler Checkout des Factory-Repositorys.
        revision (str): Factory-Version, zum Beispiel ein Tag oder Commit.
        url (str): URL der Quelle.
        context (dict): Bekannte Angaben zum Projekt, zum Beispiel "res" (Requirements Engineers) und
            "po" (Product Owner).
        connector (str | None): Art der Quelle; None leitet sie aus der URL ab.
        engine (str | None): Gewünschte KI; None nimmt die Voreinstellung.

    Returns:
        dict: changes, preserved und conflicts sowie "expected": Prüfsummen der Dateien, wie sie beim
        Planen aussahen.

    Raises:
        ValueError: Wenn Projekt, Version oder Angaben nicht passen.
    """
    project, factory = project.resolve(), factory.resolve()
    if project == factory:
        raise ValueError('Initialisierung nur im Fachprojekt, nicht im Methodenrepository.')
    if Path(git(project, 'rev-parse', '--show-toplevel')).resolve() != project:
        raise ValueError('Als Projektpfad die Wurzel des Git-Checkouts verwenden.')
    if revision.startswith('-'):
        raise ValueError('Ungültige Factory-Referenz.')
    commit = git(factory, 'rev-parse', '--verify', f'{revision}^{{commit}}')
    url = checked_url(url)
    factory_url = git(factory, 'remote', 'get-url', 'origin')
    # URLs mit Zugangsdaten ablehnen, statt sie in eine Projektdatei zu schreiben.
    if '://' in factory_url:
        checked_url(factory_url)
    template = git(factory, 'show', f'{commit}:.gitlab/issue_templates/Feature.md') + '\n'
    config = git(factory, 'show', f'{commit}:templates/factory-projekt.md') + '\n'
    # Platzhalter der Vorlage factory-projekt.md durch die Angaben dieses Projekts ersetzen.
    values = {
        '<URL des Methodenrepositorys>': factory_url,
        '<vollständige Commit-ID; bei Änderung bewusst aktualisieren>': commit,
        '<Ablage mit genau diesem Stand>': f'Factory-Repository; versioniert lesen mit git show {commit}:PFAD; lokaler Checkout aus Skillbereitstellung',
        '<Projekt-URL>': url,
        '<Personen und @Kennungen>': context.get('res', 'Offen – im Fachprojekt zu benennen'),
        '<benannte Person und Kontakt>': context.get('po', 'Offen – im Fachprojekt zu benennen'),
        '<Session-Zuordnung und tatsächlicher GitLab-Verfasser>': context.get('analyst', 'Offen – beim ersten Lauf zuordnen'),
        '<vorhandene Fundstelle oder offen>': context.get('overview', 'Offen'),
        '<vorhandene Datei, z. B. domain-model.md, oder anzulegende Fundstelle>': context.get('domain_model', 'Offen – vorhandene Fundstelle zuerst prüfen'),
        '<vorhandene Datei, z. B. object-model.md, oder anzulegende Fundstelle>': context.get('object_model', 'Offen – vorhandene Fundstelle zuerst prüfen'),
        '<vorhandenes Register oder festgelegte führende Abschnitte; IDs vor Vergabe prüfen>': context.get('questions', 'Offen – vorhandene Register zuerst prüfen'),
        '<vorhandene Verzeichnisse beziehungsweise Index oder offen>': context.get('decisions_sources', 'Offen'),
    }
    for key, value in values.items():
        if key not in config:
            raise ValueError(f'Projektvorlage unterstützt erwartetes Feld nicht: {key}')
        config = config.replace(key, cell(value))
    # 1. factory.md: neu anlegen oder prüfen, ob die vorhandene Bindung dieselbe ist.
    changes, conflicts, preserved = {}, [], []
    config_path = safe_target(project, 'factory.md')
    if config_path.exists():
        current = config_path.read_text()
        if table_value(current, 'Verwendeter Factory-Commit') != commit or source_url(current) != url or table_value(current, 'Factory-Repository') != factory_url:
            conflicts.append('factory.md: vorhandene Bindung zuerst prüfen; kein automatischer Versionswechsel')
        else:
            preserved.append('factory.md')
    else:
        changes['factory.md'] = config
    # 2. Feature-Vorlage: Eine abweichende Vorlage des Projekts wird nie überschrieben. Die der
    # Factory bekommt dann einen eigenen Dateinamen.
    configured_template = table_value(config_path.read_text(), 'Feature-Vorlage') if config_path.exists() else None
    template_name = configured_template or '.gitlab/issue_templates/Feature.md'
    allowed_templates = ('.gitlab/issue_templates/Feature.md', '.gitlab/issue_templates/Feature-Factory.md')
    if template_name not in allowed_templates:
        raise ValueError('Nicht unterstützter aktiver Vorlagenpfad; bestehenden Pfad zuerst abgleichen.')
    target = safe_target(project, template_name)
    if configured_template:
        # Eine ausdrücklich gebundene Vorlage darf Anpassungen des Projekts enthalten.
        if target.exists():
            preserved.append(template_name)
        else:
            changes[template_name] = template
    else:
        if target.exists() and target.read_text().rstrip() != template.rstrip():
            template_name = '.gitlab/issue_templates/Feature-Factory.md'
            target = safe_target(project, template_name)
        if target.exists():
            if target.read_text().rstrip() != template.rstrip():
                conflicts.append(f'{template_name}: bestehende abweichende Vorlage bleibt erhalten')
            else:
                preserved.append(template_name)
        else:
            changes[template_name] = template
    # 3. AGENTS.md: Abschnitt zwischen den Markierungen BEGIN und END anhängen.
    agents = safe_target(project, 'AGENTS.md')
    existing = agents.read_text() if agents.exists() else ''
    if BEGIN in existing or END in existing:
        if existing.count(BEGIN) != 1 or existing.count(END) != 1:
            conflicts.append('AGENTS.md: uneindeutige Factory-Markierungen')
        else:
            block = re.search(re.escape(BEGIN) + r'.*?' + re.escape(END), existing, re.S)
            if not block or block.group().strip() != BLOCK.strip():
                conflicts.append('AGENTS.md: vorhandenen Factory-Einstieg zuerst abgleichen')
            else:
                preserved.append('AGENTS.md')
    else:
        changes['AGENTS.md'] = existing.rstrip() + ('\n\n' if existing.strip() else '') + BLOCK
    # 4. Die übrigen Bestandteile planen ihre Dateien selbst und tragen sie in changes ein.
    plan_claude_entry(project, changes, preserved, conflicts)
    plan_ui_workspace(project, factory, commit, config_path.read_text() if config_path.exists() else config, changes, preserved)
    plan_source(project, url, template, changes, preserved, conflicts, connector, engine,
                lambda token: workflow_text(factory, commit, token))
    return {'project': str(project), 'factory_commit': commit, 'template': template_name,
            'changes': changes, 'preserved': preserved, 'conflicts': conflicts,
            'expected': {name: hashlib.sha256((project / name).read_bytes()).hexdigest()
                         if (project / name).exists() else None for name in changes}}


def apply(result: dict) -> None:
    """Schreibt die geplanten Dateien.

    Vorher wird für jede Datei geprüft, ob sie noch so aussieht wie beim Planen. Jede Datei entsteht
    zuerst unter einem vorläufigen Namen und wird dann umbenannt, damit nie eine halbe Datei liegen bleibt.

    Args:
        result (dict): Ergebnis von plan() oder plan_update().

    Raises:
        ValueError: Wenn es Konflikte gibt oder eine Datei inzwischen geändert wurde.
    """
    if result['conflicts']:
        raise ValueError('Lokale Konflikte vor Änderungen auflösen.')
    root = Path(result['project'])
    for relative, expected in result['expected'].items():
        target = safe_target(root, relative)
        actual = hashlib.sha256(target.read_bytes()).hexdigest() if target.exists() else None
        if actual != expected:
            raise ValueError(f'Zwischenzeitliche Änderung erhalten: {relative}')
    for relative, content in result['changes'].items():
        target = safe_target(root, relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=target.parent, delete=False) as out:
            out.write(content)
            temporary = Path(out.name)
        os.chmod(temporary, (target.stat().st_mode & 0o777) if target.exists() else 0o644)
        temporary.replace(target)


def main() -> int:
    """Wertet die Kommandozeile aus und gibt den Plan oder das Ergebnis als JSON aus.

    Returns:
        int: Exitcode: 0 bei Erfolg, 2 bei Konflikten oder Fehlern.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--project-root', required=True, type=Path)
    parser.add_argument('--project-url', required=True, help='GitLab-Projekt, GitHub-Repository oder Linear-Team')
    parser.add_argument('--source', choices=('gitlab', 'github', 'linear'), help='Sonst aus der URL abgeleitet')
    parser.add_argument('--engine', choices=('codex', 'claude', 'mistral'),
                        help='KI, die die Worker ausführt; ohne Angabe codex')
    parser.add_argument('--factory-root', required=True, type=Path)
    parser.add_argument('--factory-ref', required=True)
    parser.add_argument('--context-json', type=Path)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    try:
        context = json.loads(args.context_json.read_text()) if args.context_json else {}
        if not isinstance(context, dict):
            raise ValueError('Kontext muss ein JSON-Objekt sein.')
        result = plan(args.project_root, args.factory_root, args.factory_ref, args.project_url, context, args.source, args.engine)
        if args.apply:
            apply(result)
        report = {k: v for k, v in result.items() if k != 'expected'}
        report.update({'changes': list(result['changes']), 'applied': args.apply and not result['conflicts']})
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2 if result['conflicts'] else 0
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        # Weder Befehle noch die Fehlerausgabe zeigen; darin könnten Zugangsdaten des Remotes stehen.
        print(json.dumps({'error': str(error) if isinstance(error, ValueError) else type(error).__name__}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    sys.exit(main())

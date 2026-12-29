#!/usr/bin/env python3
"""Installiert die Skills der Factory in den persönlichen Skill-Ordner einer KI.

Kopiert wird immer ein fester Git-Stand der Factory, nie der Arbeitsordner. Produktdaten und
Geheimnisse werden nicht kopiert. Neben jedem Skill liegt danach ein Nachweis (RECORD) mit den
Prüfsummen. Daran erkennt die nächste Installation, ob jemand eine Datei von Hand geändert hat;
solche Änderungen werden nie überschrieben.

Beispiel:

    python3 scripts/install_factory_skills.py --for claude --with-maintenance
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

RECORD = '.factory-skill-install.json'
SELECTED = ('use-analyst', 'azure-devops')
MAINTENANCE = ('initialize-factory', 'update-factory')
# Hier sucht jede KI ihre persönlichen Skills.
SKILL_DIRS = {'claude': Path.home()/'.claude/skills', 'codex': Path.home()/'.codex/skills',
              'mistral': Path.home()/'.vibe/skills'}


def git(root, *args):
    """Führt einen Git-Befehl aus und liefert seine Ausgabe.

    Args:
        root (Path): Ordner des Repositorys.
        *args (str): Git-Befehl mit Argumenten.

    Returns:
        bytes: Unveränderte Ausgabe.

    Raises:
        CalledProcessError: Wenn Git einen Fehler meldet.
    """
    return subprocess.check_output(['git', '-C', str(root), *args], stderr=subprocess.PIPE)


def digest(data):
    """Bildet die SHA-256-Prüfsumme.

    Args:
        data (bytes): Inhalt einer Datei.

    Returns:
        str: Prüfsumme als Hex-Text.
    """
    return hashlib.sha256(data).hexdigest()


def install(root, revision, destination, maintenance=False):
    """Installiert oder aktualisiert die Skills in einem Ordner.

    Zuerst werden alle Skills geprüft, danach wird geschrieben. Bei einem Problem bleibt alles, wie es war.

    Args:
        root (Path): Lokaler Checkout der Factory.
        revision (str): Version, die installiert wird, zum Beispiel "HEAD".
        destination (Path): Skill-Ordner der KI.
        maintenance (bool): True installiert auch die Skills zum Einrichten und Aktualisieren.

    Returns:
        dict: Installierter Commit, Skills und geänderte Dateien.

    Raises:
        ValueError: Wenn ein Skill fehlt, ein Link im Weg ist oder eine Datei von Hand geändert wurde.
    """
    root, destination = Path(root).resolve(), Path(destination).expanduser().resolve()
    if revision.startswith('-'):
        raise ValueError('Ungültige Quellreferenz.')
    commit = git(root, 'rev-parse', '--verify', f'{revision}^{{commit}}').decode().strip()
    names = SELECTED + (MAINTENANCE if maintenance else ())
    plans = []
    for name in names:
        prefix = f'.agents/skills/{name}/'
        # Dateien des Skills direkt aus dem Git-Stand lesen; nur normale Dateien sind erlaubt.
        entries = git(root, 'ls-tree', '-rz', commit, '--', prefix).split(b'\0')
        files = {}
        for entry in filter(None, entries):
            info, raw_path = entry.split(b'\t', 1)
            if info.split()[0] not in (b'100644', b'100755'):
                raise ValueError('Nur reguläre versionierte Skill-Dateien werden installiert.')
            path = raw_path.decode()
            relative = path.removeprefix(prefix)
            if not relative or '..' in Path(relative).parts:
                raise ValueError('Ungültiger Skill-Pfad.')
            files[relative] = git(root, 'show', f'{commit}:{path}')
        if 'SKILL.md' not in files:
            raise ValueError(f'Skill fehlt in dieser Factory-Version: {name}')
        target = destination/name
        if target.is_symlink():
            raise ValueError(f'Vorhandener Skill ist ein symbolischer Link: {name}')
        # Welche Prüfsummen hat die letzte Installation hinterlassen?
        previous = {}
        record = target/RECORD
        reference_path = target/'references/local-factory.json'
        for checked in (record, reference_path, target/'references'):
            if checked.is_symlink():
                raise ValueError(f'Symbolischer Link in lokaler Skillverwaltung: {name}')
        if record.exists():
            previous = json.loads(record.read_text()).get('files', {})
            if not isinstance(previous, dict) or any(Path(p).is_absolute() or '..' in Path(p).parts for p in previous):
                raise ValueError('Ungültiger lokaler Installationsnachweis.')
        else:
            # Dateien aus älteren Installationen nur übernehmen, wenn sie der dort vermerkten
            # Factory-Version genau entsprechen.
            legacy = reference_path if reference_path.exists() else destination/'initialize-factory/references/local-factory.json'
            if legacy.exists() and not legacy.is_symlink():
                binding = json.loads(legacy.read_text())
                if Path(binding.get('factory_root', '')).resolve() == root:
                    old_ref = binding.get('factory_ref', '')
                    if old_ref and not old_ref.startswith('-'):
                        for relative in files:
                            try:
                                previous[relative] = digest(git(root, 'show', f'{old_ref}:{prefix}{relative}'))
                            except subprocess.CalledProcessError:
                                pass
        # Jede vorhandene Datei muss der alten oder der neuen Fassung entsprechen, sonst wurde sie
        # angepasst.
        for relative in set(files) | set(previous):
            path = target/relative
            if path.is_symlink() or any(parent.is_symlink() for parent in path.parents if parent != destination and destination in parent.parents):
                raise ValueError(f'Skill-Ziel enthält einen symbolischen Link: {name}')
            if path.exists():
                actual = digest(path.read_bytes())
                allowed = {previous.get(relative)}
                if relative in files:
                    allowed.add(digest(files[relative]))
                if actual not in allowed:
                    raise ValueError(f'Lokale Skill-Anpassung erhalten; vor Update abgleichen: {name}/{relative}')
        plans.append((name, target, files, previous))
    # Erst schreiben, wenn alle ausgewählten Skills die Prüfung bestanden haben.
    changed = []
    for name, target, files, previous in plans:
        for relative, content in files.items():
            path = target/relative
            if not path.exists() or path.read_bytes() != content:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
                changed.append(f'{name}/{relative}')
        for relative in set(previous)-set(files):
            path = target/relative
            if path.exists():
                path.unlink()
                changed.append(f'{name}/{relative} (entfernt)')
        # Festhalten, aus welchem Checkout und Commit der Skill stammt.
        references = target/'references'
        references.mkdir(exist_ok=True)
        location = json.dumps({'factory_root':str(root), 'factory_ref':commit}, ensure_ascii=False, indent=2)+'\n'
        local = references/'local-factory.json'
        if local.is_symlink():
            raise ValueError('Lokale Factory-Referenz ist ein symbolischer Link.')
        if not local.exists() or local.read_text() != location:
            local.write_text(location)
            changed.append(f'{name}/references/local-factory.json')
        record_text = json.dumps({'factory_ref':commit, 'files':{p:digest(data) for p,data in files.items()}},indent=2)+'\n'
        if not (target/RECORD).exists() or (target/RECORD).read_text()!=record_text:
            (target/RECORD).write_text(record_text)
    return {'factory_commit':commit, 'skills':list(names), 'changed':changed, 'destination':str(destination)}


def main():
    """Wertet die Kommandozeile aus und installiert für die gewählten KIs.

    Returns:
        int: Exitcode: 0 bei Erfolg, 2 bei einem Fehler.
    """
    parser=argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--factory-root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--factory-ref',default='HEAD')
    parser.add_argument('--for',dest='engine',choices=tuple(SKILL_DIRS)+('both','all'),default='codex',
                        help='Für welche KI installieren: claude, codex, mistral, both (claude und codex) oder all')
    parser.add_argument('--skills-dir',type=Path,help='Abweichender Zielordner; nur mit --for claude oder codex')
    parser.add_argument('--with-maintenance',action='store_true')
    args=parser.parse_args()
    try:
        if args.skills_dir and args.engine in ('both','all'):raise ValueError('--skills-dir nur mit einer einzelnen KI angeben.')
        targets=[args.skills_dir] if args.skills_dir else [SKILL_DIRS[e] for e in {'both':('claude','codex'),'all':tuple(SKILL_DIRS)}.get(args.engine,(args.engine,))]
        results=[install(args.factory_root,args.factory_ref,t,args.with_maintenance) for t in targets]
        print(json.dumps(results[0] if len(results)==1 else results,ensure_ascii=False,indent=2))
        return 0
    except (ValueError,OSError,subprocess.CalledProcessError) as error:
        print(json.dumps({'error':str(error) if isinstance(error,ValueError) else type(error).__name__},ensure_ascii=False))
        return 2


if __name__=='__main__':
    sys.exit(main())

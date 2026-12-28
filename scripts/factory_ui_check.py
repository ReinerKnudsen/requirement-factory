#!/usr/bin/env python3
"""Zeigt einen UI-Entwurf in einem echten Browser ohne Fenster: Bilder, Skriptfehler, kleine Klicktests.

    python3 factory_ui_check.py ui-design/entwuerfe/feature-2/prototyp.html
    python3 factory_ui_check.py prototyp.html --state fehler --width 1180 768
    python3 factory_ui_check.py prototyp.html --test pruefung.js

--state öffnet die Datei mit "#fehler" am Ende; so zeigt ein Prototyp jeden seiner Zustände.
--test führt ein Skript in der geladenen Seite aus und gibt seine console.log-Zeilen aus, zum Beispiel:

    document.querySelector('[data-ui="Speichern"]').click();
    console.log(document.querySelectorAll('.fehler').length === 3 ? 'ok' : 'FEHLER: 3 Meldungen erwartet');

Die Bilder landen in .ui-check/ im aktuellen Ordner; Git ignoriert diesen Ordner.
Exitcode: 0 = kein Skriptfehler, 1 = Skriptfehler, 2 = Datei fehlt, 3 = kein nutzbarer Browser.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

NAMES=('google-chrome','google-chrome-stable','chromium','chromium-browser','chrome','msedge')
APPS=('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome','/Applications/Chromium.app/Contents/MacOS/Chromium',
      '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
      r'C:\Program Files\Google\Chrome\Application\chrome.exe',r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
CONSOLE=re.compile(r'CONSOLE[:(]\d+\)?\] "(.*)", source: ')
ERROR=re.compile(r'Uncaught|SyntaxError|Refused to|Failed to load')


def browser():
    """Sucht einen Browser: zuerst FACTORY_BROWSER, sonst den ersten installierten auf Chromium-Basis.

    Returns:
        str | None: Pfad des Programms oder None.
    """
    own=os.environ.get('FACTORY_BROWSER')
    if own:return own
    return next(filter(None,map(shutil.which,NAMES)),None) or next((a for a in APPS if Path(a).is_file()),None)


def show(program,page,state,size,picture=None):
    """Lädt die Seite einmal.

    Args:
        program (str): Pfad des Browsers.
        page (Path): HTML-Datei.
        state (str): Zustand, der als #<Name> angehängt wird; leer für den Start.
        size (tuple[int, int]): Breite und Höhe des Fensters.
        picture (Path | None): Ziel für ein Bild; None lädt nur die Seite.

    Returns:
        list[str]: Zeilen der Browser-Konsole.

    Raises:
        OSError: Wenn der Browser scheitert.
    """
    with tempfile.TemporaryDirectory() as profile:
        command=[program,'--headless','--disable-gpu','--no-first-run',f'--user-data-dir={profile}','--enable-logging=stderr',
                 '--host-resolver-rules=MAP * ~NOTFOUND','--hide-scrollbars','--virtual-time-budget=4000',f'--window-size={size[0]},{size[1]}',
                 f'--screenshot={picture}' if picture else '--dump-dom',page.as_uri()+(f'#{state}' if state else '')]
        if hasattr(os,'geteuid') and os.geteuid()==0:command.insert(1,'--no-sandbox')  # sonst startet Chrome nicht als root
        done=subprocess.run(command,capture_output=True,text=True,errors='replace',timeout=90)
    if done.returncode or picture and not picture.is_file():
        raise OSError(done.stderr.strip()[-600:] or 'Der Browser hat sich ohne Meldung beendet.')
    return CONSOLE.findall(done.stderr)


def main(argv=None):
    """Wertet die Kommandozeile aus, macht Bilder oder führt den Test aus.

    Args:
        argv (list[str] | None): Argumente der Kommandozeile; None bedeutet: die echten aus sys.argv.

    Returns:
        int: Exitcode, siehe Beschreibung des Skripts.
    """
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('file',type=Path)
    p.add_argument('--state',nargs='*',default=[''],help='Zustände, die als #<Name> geöffnet werden')
    p.add_argument('--width',type=int,nargs='*',default=[1180,768])
    p.add_argument('--height',type=int,default=1400)
    p.add_argument('--test',type=Path,help='Skript, das in der geladenen Seite läuft')
    args=p.parse_args(argv)
    page=args.file.resolve()
    if not page.is_file():print(f'{args.file} fehlt.',file=sys.stderr);return 2
    program=browser()
    if not program:
        print('Kein Browser gefunden; der Entwurf ist nicht im Browser geprüft.');return 3
    out=Path('.ui-check').resolve();out.mkdir(exist_ok=True)
    (out/'.gitignore').write_text('*\n',encoding='utf-8')
    lines=[]
    try:
        if args.test:
            # Der Test kommt in eine Kopie der Seite; der Entwurf selbst bleibt unverändert.
            copy=out/f'test-{page.name}'
            script=args.test.read_text(encoding='utf-8').replace('</script','<\\/script')
            copy.write_text(page.read_text(encoding='utf-8')+f'\n<script>addEventListener("load",()=>{{\n{script}\n}})</script>\n',encoding='utf-8')
            lines=show(program,copy,args.state[0] if args.state else '',(args.width[0],args.height))
        else:
            for state in args.state or ['']:
                for width in args.width:
                    name=re.sub(r'[^\w-]+','-',f'{page.stem}-{state or "start"}-{width}')+'.png'
                    lines+=show(program,page,state,(width,args.height),out/name)
                    print(f'Bild: {out/name}')
    except (OSError,subprocess.TimeoutExpired) as error:
        print(f'Der Browser startet hier nicht; der Entwurf ist nicht im Browser geprüft. {error}');return 3
    for line in dict.fromkeys(lines):print(f'Konsole: {line}')
    return 1 if any(ERROR.search(line) for line in lines) else 0


if __name__=='__main__':sys.exit(main())

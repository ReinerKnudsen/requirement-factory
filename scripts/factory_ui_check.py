#!/usr/bin/env python3
"""Shows a UI draft in a real browser without a window: pictures, script errors, and small click tests.

    python3 factory_ui_check.py ui-design/entwuerfe/feature-2/prototyp.html
    python3 factory_ui_check.py prototyp.html --state fehler --width 1180 768
    python3 factory_ui_check.py prototyp.html --test pruefung.js

--state opens the file with "#fehler" at the end; a prototype can show any of its states that way.
--test runs a script in the loaded page and prints its console.log lines, for example:

    document.querySelector('[data-ui="Speichern"]').click();
    console.log(document.querySelectorAll('.fehler').length === 3 ? 'ok' : 'FEHLER: 3 Meldungen erwartet');

The pictures land in .ui-check/ beside the current folder's files; Git ignores that folder.
Exit code: 0 = no script error, 1 = script errors, 3 = no browser on this machine.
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
    """FACTORY_BROWSER, else the first Chromium-like browser that is installed."""
    own=os.environ.get('FACTORY_BROWSER')
    if own:return own
    return next(filter(None,map(shutil.which,NAMES)),None) or next((a for a in APPS if Path(a).is_file()),None)


def show(program,page,state,size,picture=None):
    """Load the page once; returns its console lines."""
    with tempfile.TemporaryDirectory() as profile:
        command=[program,'--headless','--disable-gpu','--no-first-run',f'--user-data-dir={profile}','--enable-logging=stderr',
                 '--host-resolver-rules=MAP * ~NOTFOUND','--hide-scrollbars','--virtual-time-budget=4000',f'--window-size={size[0]},{size[1]}',
                 f'--screenshot={picture}' if picture else '--dump-dom',page.as_uri()+(f'#{state}' if state else '')]
        if hasattr(os,'geteuid') and os.geteuid()==0:command.insert(1,'--no-sandbox')  # Chrome refuses to run as root otherwise
        done=subprocess.run(command,capture_output=True,text=True,errors='replace',timeout=90)
    if done.returncode or picture and not picture.is_file():
        raise OSError(done.stderr.strip()[-600:] or 'Der Browser hat sich ohne Meldung beendet.')
    return CONSOLE.findall(done.stderr)


def main(argv=None):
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

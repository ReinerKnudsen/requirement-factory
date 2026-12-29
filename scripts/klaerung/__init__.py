"""Klärungs-UI: zeigt den Dialog eines Features und schreibt die Antworten des RE (siehe klaerungs-ui.md).

    server.py   nimmt die Anfragen des Browsers entgegen
    access.py   bündelt alles zum Fachprojekt (Klasse Workspace)
    dialog.py   erkennt Fragen und Annahmen in den Kommentaren
    phases.py   sagt, welches Label der RE als Nächstes setzen darf
    pbis.py     liest PBIs, Fachmodelle und UI-Entwürfe aus Git
    entries.py  findet, wofür eine Kennung wie R-07 steht
    chat.py     beantwortet Fragen über alle Features hinweg
    ui/         die Webseite selbst (HTML, CSS, JavaScript)
"""

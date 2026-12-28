"""Einheitlicher Zugriff auf Requirement-Quellen (GitLab, GitHub Issues, Linear).

Die Factory kennt nur ihr eigenes kleines Modell (model.py). Alles, was nur für einen
Tracker gilt, steht in genau einem Connector-Modul. Welchen Connector ein Fachprojekt
verwendet, steht in seiner factory-source.json (config.py).

So greifen die Module ineinander:

    cli.py       nimmt einen Befehl entgegen
    registry.py  sucht den passenden Connector und verbindet ihn
    config.py    liest factory-source.json
    common.py    liest den Token, prüft Texte, kennt die Phasenlabels
    base.py      gemeinsame Schnittstelle aller Connectoren
    github.py, gitlab.py, linear.py   je ein Tracker
    model.py     Feature, Kommentar, Verfasser
    ticket.py    Aufbau der Issue-Beschreibung

Verwendet wird nur die Standardbibliothek von Python. So läuft der Helfer in jedem
Fachprojekt, ohne dass jemand Pakete installieren muss.
"""

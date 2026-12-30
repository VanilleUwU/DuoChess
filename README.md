# DuoChess Bot

Ein Python-Bot, der auf einem PC laeuft, ein Android-Geraet via ADB steuert,
Schach-Screenshots des Duolingo-Schachspiels auswertet und Zuege mit der staerksten Stockfish-Engine berechnet.

## Features

- **Stockfish Download**: Holt automatisch den neuesten offiziellen Release (AVX2/BMI2).
- **ADB-Steuerung**: Screenshots und Touch-Eingaben.
- **Manuelle Kalibrierung**: Tkinter-GUI zum pixel-genauen Einrahmen des Bretts.
- **Manuelle Templates**: Tkinter-GUI zum pixel-genauen Ausschneiden aller Figuren.
- **Board-Erkennung**: OpenCV Template-Matching pro Feld -> python-chess Board.
- **Engine-Integration**: UCI-Kommunikation mit Stockfish, konfigurierbare Tiefe/Zeit.
- **Bot-Loop**: Pollt, erkennt, berechnet, fuehrt aus; mit Dry-Run-Modus.

## Voraussetzungen

- Windows 10/11, Python 3.10+, ADB in PATH
- Android-Geraet mit aktiviertem USB-Debugging
- Python-Pakete: `pip install -r requirements.txt`

## Setup

1. Abhaengigkeiten installieren: `pip install -r requirements.txt`
2. Stockfish herunterladen: `python download_stockfish.py` (optional `--no-avx2`)
3. Geraet pruefen: `adb devices`
4. Kalibrierung: `python calibrate.py`
5. Templates erstellen: `python create_templates.py`

## Kommandozeilen-Hilfe

Die aktuelle Liste der Optionen liefert nach Installation der Python-Abhängigkeiten:

```sh
python chess_bot.py --help
```

Die früher dokumentierten Optionen `--color`, `--white-at-bottom`,
`--black-at-bottom` und `--no-swipe` existieren nicht mehr.

**Wichtig:** `--dry-run` unterbindet Touch-Eingaben im geprüften Zug-Zweig,
ist aber kein Offline-Modus. Bei normaler Initialisierung wird weiterhin auf
ADB zugegriffen, die Engine gestartet und im Ablauf können Screenshots
erstellt werden. Verwende diesen Modus daher nicht als Ersatz für einen Test
ohne Gerätezugriff.

## Offline-Tests

```sh
python -m unittest discover -s tests -v
```

Die Tests prüfen die Kommandozeilen-Hilfe, ungültige numerische Argumente,
den isolierten Dry-Run-Zweig mit simulierten Abhängigkeiten sowie unter POSIX
die Berechtigungen neu erstellter Laufzeitordner. Simulierte UCI-Ausgaben prüfen zudem,
ob ein Engine-Abbruch beim Start und bei der Zugsuche erkannt wird. Sie kontaktieren kein
Android-Gerät und starten keine Stockfish-Engine. Sie sind kein Nachweis
einer funktionierenden Bilderkennung oder Geräteanbindung.

## Ordnerstruktur

- `engine/` Stockfish-Binary + engine_path.json
- `templates/` Figuren-Templates
- `config/` calibration.json
- `screenshots/` gemachte Screenshots

Laufzeitordner werden unter POSIX mit privaten Berechtigungen (0700) angelegt.
Die Berechtigungen bereits vorhandener Verzeichnisse werden nicht verändert.
Prüfe diese separat, besonders bei Screenshots und Kalibrierungsdaten.

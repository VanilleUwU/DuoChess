# DuoChess Bot

Ein Python-Bot, der auf einem PC laeuft, ein Android-Geraet via ADB steuert,
Schach-Screenshots des Duolingo-Schachspiels auswertet und Zuege mit der staerksten Stockfish-Engine berechnet.

## Features

- **Stockfish Download**: Holt automatisch den neuesten offiziellen Release (AVX2/BMI2).
- **ADB-Steuerung**: Screenshots, Tap und Swipe Input.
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

## Bot starten

```
python chess_bot.py --color white --depth 15 --movetime 1500
```

Optionen:
- `--color white|black`
- `--depth N` / `--movetime MS`
- `--white-at-bottom` / `--black-at-bottom`
- `--poll S` Sekunden zwischen Polls
- `--no-swipe` Tap statt Swipe
- `--promote q|r|b|n`
- `--dry-run` keine Touch-Inputs
- `--once` ein Zyklus

## Ordnerstruktur

- `engine/` Stockfish-Binary + engine_path.json
- `templates/` Figuren-Templates
- `config/` calibration.json
- `screenshots/` gemachte Screenshots
"""Globale Konfiguration und Pfade für DuoChess."""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENGINE_DIR = os.path.join(BASE_DIR, "engine")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
CONFIG_DIR = os.path.join(BASE_DIR, "config")
SCREENSHOTS_DIR = os.path.join(BASE_DIR, "screenshots")

CONFIG_FILE = os.path.join(CONFIG_DIR, "calibration.json")
ENGINE_PATH_FILE = os.path.join(ENGINE_DIR, "engine_path.json")

for d in (ENGINE_DIR, TEMPLATES_DIR, CONFIG_DIR, SCREENSHOTS_DIR):
    # Screenshots and calibration data must not be readable by other local users.
    # Existing directories retain permissions chosen by the operator.
    os.makedirs(d, mode=0o700, exist_ok=True)

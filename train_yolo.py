"""
Sammelt echte Trainingsdaten aus Screenshots und retrainiert YOLO.
Mit "empty" Klasse fuer leere Felder - verhindert False Positives.
"""
import os
import json
import random
import shutil

import numpy as np
from PIL import Image, ImageEnhance

import config

TEMPLATES_DIR = config.TEMPLATES_DIR
DATASET_DIR = os.path.join(config.BASE_DIR, "yolo_dataset")
MODELS_DIR = os.path.join(config.BASE_DIR, "models")
SCREENSHOTS_DIR = config.SCREENSHOTS_DIR

CLASSES = [
    "bishop_black", "bishop_white",
    "king_black", "king_white",
    "knight_black", "knight_white",
    "pawn_black", "pawn_white",
    "queen_black", "queen_white",
    "rook_black", "rook_white",
    "empty",
]

STARTPOS = [
    "RNBQKBNR", "PPPPPPPP", "........", "........",
    "........", "........", "pppppppp", "rnbqkbnr"
]

TARGET_SIZE = 96
NUM_AUG_PER_REAL = 10
NUM_AUG_PER_TEMPLATE = 15
NUM_AUG_PER_EMPTY = 80


def load_templates():
    templates = {}
    if not os.path.isdir(TEMPLATES_DIR):
        return templates
    for fn in os.listdir(TEMPLATES_DIR):
        if not fn.lower().endswith(".png"):
            continue
        stem = fn[:-4]
        parts = stem.split("_")
        if len(parts) == 3:
            piece_name, color, bg = parts
            cls = f"{piece_name}_{color}"
            if cls not in CLASSES:
                continue
            if cls not in templates:
                templates[cls] = []
            templates[cls].append(Image.open(os.path.join(TEMPLATES_DIR, fn)).convert("RGBA"))
        elif len(parts) == 2:
            piece_name, color = parts
            cls = f"{piece_name}_{color}"
            if cls not in CLASSES:
                continue
            if cls not in templates:
                templates[cls] = []
            templates[cls].append(Image.open(os.path.join(TEMPLATES_DIR, fn)).convert("RGBA"))
    return templates


def make_background(w, h, brightness=None):
    # Helligkeitsbereiche an echte Screenshots angepasst:
    # dunkle Felder ~36-58, helle Felder ~78-122 (gemessene BGR-Mittelwerte).
    if brightness == "light":
        base = random.randint(70, 130)
    elif brightness == "dark":
        base = random.randint(25, 70)
    else:
        base = random.randint(70, 130) if random.random() > 0.5 else random.randint(25, 70)
    bg = np.full((h, w, 3), base, dtype=np.uint8)
    noise = np.random.randint(-15, 15, (h, w, 3), dtype=np.int16)
    bg = np.clip(bg.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    return Image.fromarray(bg, "RGB")


def make_empty_cell(target_size=TARGET_SIZE):
    """Erzeugt ein leeres Feld (nur Hintergrund, keine Figur)."""
    bg = make_background(target_size, target_size)
    result = bg.convert("RGB")
    if random.random() > 0.5:
        result = ImageEnhance.Brightness(result).enhance(random.uniform(0.8, 1.2))
    if random.random() > 0.5:
        result = ImageEnhance.Contrast(result).enhance(random.uniform(0.9, 1.1))
    return result


def augment_piece(template_rgba, target_size=TARGET_SIZE):
    w, h = template_rgba.size
    scale = random.uniform(0.85, 1.15)
    new_w = max(20, int(w * scale))
    new_h = max(20, int(h * scale))
    tpl = template_rgba.resize((new_w, new_h), Image.LANCZOS)
    bg = make_background(target_size, target_size)
    offx = random.randint(0, max(0, target_size - new_w))
    offy = random.randint(0, max(0, target_size - new_h))
    bg.paste(tpl, (offx, offy), tpl)
    result = bg.convert("RGB")
    if random.random() > 0.5:
        result = ImageEnhance.Brightness(result).enhance(random.uniform(0.7, 1.3))
    if random.random() > 0.5:
        result = ImageEnhance.Contrast(result).enhance(random.uniform(0.8, 1.2))
    return result


def augment_crop(crop_img, target_size=TARGET_SIZE):
    result = crop_img.convert("RGB").resize((target_size, target_size), Image.LANCZOS)
    if random.random() > 0.5:
        result = ImageEnhance.Brightness(result).enhance(random.uniform(0.8, 1.2))
    if random.random() > 0.5:
        result = ImageEnhance.Contrast(result).enhance(random.uniform(0.9, 1.1))
    return result


LABELS_FILE = os.path.join(SCREENSHOTS_DIR, "labels.json")


def _load_screenshot_labels():
    """Ladet optionale manuelle Labels fuer Screenshots.

    Format (labels.json im screenshots-Ordner):
    {
        "shot_xxx.png": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        ...
    }
    Die FEN-Reihenfolge ist von oben nach unten (visuell), Reihe 8 zuerst.
    Fehlt eine Datei oder ist der Wert "startpos", wird STARTPOS verwendet.
    Fehlt die labels.json komplett, werden KEINE echten Crops verwendet,
    da eine blind als STARTPOS gelabelte Stellung das Modell zerstoert.
    """
    if not os.path.exists(LABELS_FILE):
        return None
    with open(LABELS_FILE) as f:
        return json.load(f)


def _fen_row_to_chars(row):
    chars = []
    for c in row:
        if c.isdigit():
            chars.extend(["."] * int(c))
        else:
            chars.append(c)
    while len(chars) < 8:
        chars.append(".")
    return chars[:8]


def collect_real_crops():
    with open(config.CONFIG_FILE) as f:
        calib = json.load(f)
    b = calib["board"]
    x0, y0, x1, y1 = b["x1"], b["y1"], b["x2"], b["y2"]
    cell_w = (x1 - x0) / 8.0
    cell_h = (y1 - y0) / 8.0

    crops = []
    empty_crops = []
    shots = [f for f in os.listdir(SCREENSHOTS_DIR) if f.endswith(".png")]
    print(f"Found {len(shots)} screenshots")

    labels = _load_screenshot_labels()
    if labels is None:
        print("Keine labels.json gefunden - überspringe echte Crops.")
        print("Erstelle screenshots/labels.json mit FEN je Screenshot")
        print("oder nutze nur Templates (synthetisches Training).")
        return [], []

    piece_map = {"k": "king", "q": "queen", "r": "rook",
                 "b": "bishop", "n": "knight", "p": "pawn"}

    for fn in shots:
        path = os.path.join(SCREENSHOTS_DIR, fn)
        img = Image.open(path).convert("RGB")
        label = labels.get(fn)
        if label is None:
            print(f"  {fn}: kein Label, überspringe")
            continue
        if label == "startpos":
            rows = STARTPOS
        else:
            rows = [_fen_row_to_chars(r) for r in label.split("/")]
            if len(rows) != 8:
                print(f"  {fn}: ungültige FEN ({len(rows)} Reihen), überspringe")
                continue

        for r in range(8):
            for f in range(8):
                sx = int(x0 + f * cell_w)
                sy = int(y0 + r * cell_h)
                ex = int(x0 + (f + 1) * cell_w)
                ey = int(y0 + (r + 1) * cell_h)
                pad = int(min(cell_w, cell_h) * 0.05)
                crop = img.crop((sx + pad, sy + pad, ex - pad, ey - pad))
                piece_char = rows[r][f]
                if piece_char == ".":
                    empty_crops.append(crop)
                else:
                    piece_name = piece_map[piece_char.lower()]
                    color = "white" if piece_char.isupper() else "black"
                    cls = f"{piece_name}_{color}"
                    crops.append((cls, crop))
    print(f"Collected {len(crops)} piece crops, {len(empty_crops)} empty crops")
    return crops, empty_crops


def generate_dataset(templates, real_crops, empty_crops):
    print("Generiere gemischtes Dataset...")
    if os.path.exists(DATASET_DIR):
        shutil.rmtree(DATASET_DIR)
    for split in ("train", "val"):
        for cls in CLASSES:
            os.makedirs(os.path.join(DATASET_DIR, split, cls), exist_ok=True)

    idx = 0
    # Templates
    for cls, tpl_list in templates.items():
        n_per_tpl = max(1, int(NUM_AUG_PER_TEMPLATE * 0.8) // max(1, len(tpl_list)))
        n_val = max(1, int(NUM_AUG_PER_TEMPLATE * 0.2) // max(1, len(tpl_list)))
        for tpl in tpl_list:
            for i in range(n_per_tpl):
                img = augment_piece(tpl)
                img.save(os.path.join(DATASET_DIR, "train", cls, f"syn_{idx:05d}.jpg"), quality=95)
                idx += 1
            for i in range(n_val):
                img = augment_piece(tpl)
                img.save(os.path.join(DATASET_DIR, "val", cls, f"syn_{idx:05d}.jpg"), quality=95)
                idx += 1

    # Echte Figuren
    for cls, crop in real_crops:
        n = int(NUM_AUG_PER_REAL * 0.8)
        for i in range(n):
            img = augment_crop(crop)
            img.save(os.path.join(DATASET_DIR, "train", cls, f"real_{idx:05d}.jpg"), quality=95)
            idx += 1
        for i in range(NUM_AUG_PER_REAL - n):
            img = augment_crop(crop)
            img.save(os.path.join(DATASET_DIR, "val", cls, f"real_{idx:05d}.jpg"), quality=95)
            idx += 1

    # Leere Felder - synthetisch
    for i in range(int(NUM_AUG_PER_EMPTY * 0.8)):
        img = make_empty_cell()
        img.save(os.path.join(DATASET_DIR, "train", "empty", f"empty_syn_{idx:05d}.jpg"), quality=95)
        idx += 1
    for i in range(NUM_AUG_PER_EMPTY - int(NUM_AUG_PER_EMPTY * 0.8)):
        img = make_empty_cell()
        img.save(os.path.join(DATASET_DIR, "val", "empty", f"empty_syn_{idx:05d}.jpg"), quality=95)
        idx += 1

    # Leere Felder - echt aus Screenshots
    for crop in empty_crops:
        n = int(NUM_AUG_PER_REAL * 0.8)
        for i in range(n):
            img = augment_crop(crop)
            img.save(os.path.join(DATASET_DIR, "train", "empty", f"empty_real_{idx:05d}.jpg"), quality=95)
            idx += 1
        for i in range(NUM_AUG_PER_REAL - n):
            img = augment_crop(crop)
            img.save(os.path.join(DATASET_DIR, "val", "empty", f"empty_real_{idx:05d}.jpg"), quality=95)
            idx += 1

    total = sum(len(files) for _, _, files in os.walk(DATASET_DIR))
    print(f"Dataset: {total} Bilder (inkl. empty Klasse)")


def train_model():
    print("Trainiere YOLOv8 (GPU)...")
    from ultralytics import YOLO
    os.makedirs(MODELS_DIR, exist_ok=True)
    model = YOLO("yolov8n-cls.pt")
    model.train(
        data=DATASET_DIR, epochs=15, imgsz=TARGET_SIZE, batch=64,
        device=0, project=MODELS_DIR, name="chess_cls", exist_ok=True,
        optimizer="AdamW", lr0=0.001,
        # Schachfiguren sind nicht spiegelsymmetrisch (z.B. Bishop/Knight
        # zeigen in eine Richtung). Horizontal-Flip wuerde das Modell
        # verwirren, daher deaktivieren.
        fliplr=0.0, flipud=0.0,
        # Mehr Diversitaet durch moderate Rotations-/Skalierungs-Augmentation.
        degrees=5.0, scale=0.2,
    )
    best = os.path.join(MODELS_DIR, "chess_cls", "weights", "best.pt")
    final = os.path.join(MODELS_DIR, "chess_cls.pt")
    if os.path.exists(best):
        shutil.copy(best, final)
        print(f"Modell gespeichert: {final}")


def main():
    templates = load_templates()
    if not templates:
        print("Keine Templates gefunden!")
        return
    print(f"Templates: {sum(len(v) for v in templates.values())} Dateien fuer {len(templates)} Klassen")
    real_crops, empty_crops = collect_real_crops()
    generate_dataset(templates, real_crops, empty_crops)
    train_model()
    print("Fertig!")


if __name__ == "__main__":
    main()
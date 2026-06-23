"""
Board-Analyse: Erkennt das Schachbrett aus einem Screenshot.

Unterstützt zwei Modi:
- Template-Matching (Standard): Graustufen + Helligkeitsvergleich
- YOLOv8 Klassifikation (--yolo): Neuronales Netz fuer robuste Erkennung
"""
import os
import json

import numpy as np
import cv2

import config

PIECE_LETTER = {
    "king": "k", "queen": "q", "rook": "r",
    "bishop": "b", "knight": "n", "pawn": "p",
}

YOLO_MODEL_PATH = os.path.join(config.BASE_DIR, "models", "chess_cls.pt")


class BoardAnalyzer:
    def __init__(self, calibration_path=None, templates_dir=None, use_yolo=False):
        if calibration_path is None:
            calibration_path = config.CONFIG_FILE
        if templates_dir is None:
            templates_dir = config.TEMPLATES_DIR

        if not os.path.exists(calibration_path):
            raise RuntimeError(f"Keine Kalibrierung gefunden: {calibration_path}. Erst calibrate.py ausfuehren.")
        with open(calibration_path) as f:
            self.calib = json.load(f)

        self.use_yolo = use_yolo
        self.yolo_model = None
        self.yolo_classes = None

        if use_yolo:
            self._load_yolo()
        else:
            self.templates = self._load_templates(templates_dir)
            if not self.templates:
                raise RuntimeError(f"Keine Templates in {templates_dir} gefunden.")

    def _load_yolo(self):
        if not os.path.exists(YOLO_MODEL_PATH):
            raise RuntimeError(f"YOLO-Modell nicht gefunden: {YOLO_MODEL_PATH}. Erst train_yolo.py ausfuehren.")
        from ultralytics import YOLO
        self.yolo_model = YOLO(YOLO_MODEL_PATH)
        self.yolo_classes = self.yolo_model.names
        print(f"YOLO-Modell geladen: {YOLO_MODEL_PATH}")
        print(f"  Klassen: {self.yolo_classes}")

    def _load_templates(self, templates_dir):
        templates = {}
        if not os.path.isdir(templates_dir):
            return templates
        for fn in os.listdir(templates_dir):
            if not fn.lower().endswith(".png"):
                continue
            stem = fn[:-4]
            parts = stem.split("_")
            if len(parts) == 3:
                piece_name, color, bg = parts
            elif len(parts) == 2:
                piece_name, color = parts
            else:
                continue
            if piece_name not in PIECE_LETTER or color not in ("white", "black"):
                continue
            img_color = cv2.imread(os.path.join(templates_dir, fn), cv2.IMREAD_COLOR)
            if img_color is None:
                continue
            img_gray = cv2.cvtColor(img_color, cv2.COLOR_BGR2GRAY)
            if piece_name not in templates:
                templates[piece_name] = {}
            templates[piece_name][color] = {
                "color_img": img_color,
                "gray_img": img_gray,
                "mean_brightness": float(img_gray.mean()),
            }
        return templates

    def _board_rect(self):
        b = self.calib["board"]
        return b["x1"], b["y1"], b["x2"], b["y2"]

    def _square_rect(self, file_idx, rank_idx, cell_w, cell_h, x0, y0):
        x1 = int(x0 + file_idx * cell_w)
        y1 = int(y0 + rank_idx * cell_h)
        x2 = int(x0 + (file_idx + 1) * cell_w)
        y2 = int(y0 + (rank_idx + 1) * cell_h)
        return x1, y1, x2, y2

    def _match_shape(self, cell_gray, tpl_gray):
        th = max(8, cell_gray.shape[0])
        tw = max(8, cell_gray.shape[1])
        timg = cv2.resize(tpl_gray, (tw, th), interpolation=cv2.INTER_AREA)
        try:
            res = cv2.matchTemplate(cell_gray, timg, cv2.TM_CCOEFF_NORMED)
        except cv2.error:
            return 0.0
        return float(res.max()) if res.size else 0.0

    def _is_empty(self, cell_gray, threshold=8.0):
        return float(cell_gray.std()) < threshold

    def _classify_cell_yolo(self, cell_bgr, conf_threshold=0.3):
        # YOLO-Klassifikation macht bei nicht-quadratischen Crops ein
        # Center-Crop, das oft Teile der Figur abschneidet. Daher vorher
        # auf Quadrat letterboxen (wie beim Training imgsz=96).
        h, w = cell_bgr.shape[:2]
        if h != w:
            sz = max(h, w)
            canvas = np.full((sz, sz, 3), 128, dtype=np.uint8)
            ox = (sz - w) // 2
            oy = (sz - h) // 2
            canvas[oy:oy + h, ox:ox + w] = cell_bgr
            cell_bgr = canvas
        results = self.yolo_model(cell_bgr, verbose=False)
        probs = results[0].probs
        if probs is None:
            return ".", 0.0
        top_idx = int(probs.top1)
        top_conf = float(probs.top1conf)
        cls_name = self.yolo_classes[top_idx]
        if cls_name == "empty":
            return ".", top_conf
        if top_conf < conf_threshold:
            return ".", top_conf
        parts = cls_name.split("_")
        if len(parts) != 2:
            return ".", top_conf
        piece_name, color = parts
        letter = PIECE_LETTER.get(piece_name, ".")
        if color == "white":
            letter = letter.upper()
        return letter, top_conf

    def analyze(self, image_path, white_at_bottom=True, threshold=0.35, debug=False):
        img = cv2.imread(image_path, cv2.IMREAD_COLOR)
        if img is None:
            raise RuntimeError(f"Bild konnte nicht geladen werden: {image_path}")

        x0, y0, x1, y1 = self._board_rect()
        bw = x1 - x0
        bh = y1 - y0
        cell_w = bw / 8.0
        cell_h = bh / 8.0

        # board[rank][file] – rank 0 = Rang 1, file 0 = Datei a.
        # Die Schleife iteriert in VISUELLER Reihenfolge (oben nach unten,
        # links nach rechts), so dass die Debug-Ausgabe dem Screenshot
        # entspricht. Die Chess-Koordinaten werden nur fuer board[][] verwendet.
        board = [["."] * 8 for _ in range(8)]
        debug_info = []

        pad_frac = 0.05 if self.use_yolo else 0.08
        pad = int(min(cell_w, cell_h) * pad_frac)

        for vis_row in range(8):       # 0 = oben, 7 = unten
            for vis_col in range(8):   # 0 = links, 7 = rechts
                # Chess-Koordinaten aus Bildschirm-Position ableiten
                if white_at_bottom:
                    rank_idx = 7 - vis_row   # oben = Rang 8
                    file_idx = vis_col       # links = Datei a
                else:
                    rank_idx = vis_row       # oben = Rang 1
                    file_idx = 7 - vis_col   # links = Datei h

                # Crop immer an visueller Position (unabhaengig der Orientierung)
                sx1 = int(x0 + vis_col * cell_w)
                sy1 = int(y0 + vis_row * cell_h)
                sx2 = int(x0 + (vis_col + 1) * cell_w)
                sy2 = int(y0 + (vis_row + 1) * cell_h)
                sx1p, sy1p, sx2p, sy2p = sx1 + pad, sy1 + pad, sx2 - pad, sy2 - pad
                if sx2p <= sx1p or sy2p <= sy1p:
                    continue
                cell = img[sy1p:sy2p, sx1p:sx2p]

                if self.use_yolo:
                    letter, conf = self._classify_cell_yolo(cell)
                    board[rank_idx][file_idx] = letter
                    if debug:
                        debug_info.append((vis_row, vis_col, conf, letter, "yolo"))
                else:
                    gray_full = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
                    cell_gray = gray_full[sy1p:sy2p, sx1p:sx2p]
                    cell_bright = float(cell_gray.mean())

                    if self._is_empty(cell_gray):
                        if debug:
                            debug_info.append((vis_row, vis_col, 0.0, ".", "empty"))
                        continue

                    best_piece = None
                    best_score = 0.0
                    for piece_name, colors in self.templates.items():
                        for color, tpl in colors.items():
                            score = self._match_shape(cell_gray, tpl["gray_img"])
                            if score > best_score:
                                best_score = score
                                best_piece = piece_name

                    if best_score < threshold or best_piece is None:
                        if debug:
                            debug_info.append((vis_row, vis_col, best_score, ".", "no_match"))
                        continue

                    tpl_w = self.templates[best_piece].get("white")
                    tpl_b = self.templates[best_piece].get("black")
                    if tpl_w and tpl_b:
                        chosen_color = "white" if abs(cell_bright - tpl_w["mean_brightness"]) <= abs(cell_bright - tpl_b["mean_brightness"]) else "black"
                    elif tpl_w:
                        chosen_color = "white"
                    else:
                        chosen_color = "black"

                    letter = PIECE_LETTER[best_piece]
                    if chosen_color == "white":
                        letter = letter.upper()
                    board[rank_idx][file_idx] = letter
                    if debug:
                        debug_info.append((vis_row, vis_col, best_score, letter, "tpl"))

        if debug:
            print("=== Debug: Feld-Erkennung (Bildschirm-Ansicht) ===")
            for vis_row in range(8):
                row_dbg = []
                for vis_col in range(8):
                    matches = [d for d in debug_info if d[0] == vis_row and d[1] == vis_col]
                    if matches:
                        _, _, sc, lt, info = matches[0]
                        row_dbg.append(f"{lt}{sc:.2f}")
                    else:
                        row_dbg.append("....")
                print(" ".join(row_dbg))

        # FEN-Generierung: immer Rang 8 zuerst, Datei a nach h.
        # Da board[rank][file] nach Schach-Koordinaten indiziert ist,
        # ist dies unabhaengig von der Bildschirm-Orientierung korrekt.
        fen_rows = []
        for rank in range(7, -1, -1):
            row = ""
            empty = 0
            for file in range(8):
                c = board[rank][file]
                if c == ".":
                    empty += 1
                else:
                    if empty:
                        row += str(empty)
                        empty = 0
                    row += c
            if empty:
                row += str(empty)
            fen_rows.append(row)
        fen = "/".join(fen_rows)
        return fen


def load_board_state(image_path, white_at_bottom=True, debug=False, use_yolo=False):
    import chess
    analyzer = BoardAnalyzer(use_yolo=use_yolo)
    fen = analyzer.analyze(image_path, white_at_bottom=white_at_bottom, debug=debug)
    full_fen = f"{fen} w - - 0 1"
    try:
        return chess.Board(fen=full_fen), full_fen
    except Exception as e:
        print(f"Ungueltige FEN erkannt: {full_fen} ({e})")
        return None, full_fen
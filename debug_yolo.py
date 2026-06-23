"""
Diagnose-Skript: Testet die YOLO-Figurenerkennung auf einem Screenshot.

Zeigt fuer jedes Feld die Top-3 Vorhersagen mit Konfidenz an und
speichert einen visuellen Debug-Overlay in debug_output/.

Verwendung:
    python debug_yolo.py
    python debug_yolo.py --image screenshots/shot_xxx.png
    python debug_yolo.py --image screenshots/shot_xxx.png --save-crops
"""
import os
import argparse

import cv2
import numpy as np

import config
from board_analyzer import BoardAnalyzer, PIECE_LETTER


def run_debug(image_path, save_crops=False, white_at_bottom=True):
    analyzer = BoardAnalyzer(use_yolo=True)
    out_dir = os.path.join(config.BASE_DIR, "debug_output")
    os.makedirs(out_dir, exist_ok=True)

    img = cv2.imread(image_path, cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError(f"Bild nicht ladbar: {image_path}")

    x0, y0, x1, y1 = analyzer._board_rect()
    bw = x1 - x0
    bh = y1 - y0
    cell_w = bw / 8.0
    cell_h = bh / 8.0

    # Overlay-Kopie für Visualisierung
    overlay = img.copy()
    # Brett-Rahmen zeichnen
    cv2.rectangle(overlay, (x0, y0), (x1, y1), (0, 255, 0), 2)

    pad = int(min(cell_w, cell_h) * 0.05)

    orient = "weiss unten" if white_at_bottom else "schwarz unten"
    print(f"Board: ({x0},{y0})-({x1},{y1})  cell={cell_w:.1f}x{cell_h:.1f}  pad={pad}  ({orient})")
    print("Top-1 Vorhersagen (Bildschirm-Ansicht, oben nach unten):\n")

    # board[rank][file] nach Schach-Koordinaten
    board = [["."] * 8 for _ in range(8)]

    for vis_row in range(8):
        row_str = []
        for vis_col in range(8):
            if white_at_bottom:
                rank_idx = 7 - vis_row
                file_idx = vis_col
            else:
                rank_idx = vis_row
                file_idx = 7 - vis_col

            # Crop an visueller Position (links oben -> rechts unten)
            sx1 = int(x0 + vis_col * cell_w)
            sy1 = int(y0 + vis_row * cell_h)
            sx2 = int(x0 + (vis_col + 1) * cell_w)
            sy2 = int(y0 + (vis_row + 1) * cell_h)
            sx1p, sy1p, sx2p, sy2p = sx1 + pad, sy1 + pad, sx2 - pad, sy2 - pad
            if sx2p <= sx1p or sy2p <= sy1p:
                row_str.append("??")
                continue
            cell = img[sy1p:sy2p, sx1p:sx2p]

            # Letterbox wie in _classify_cell_yolo
            h, w = cell.shape[:2]
            if h != w:
                sz = max(h, w)
                canvas = np.full((sz, sz, 3), 128, dtype=np.uint8)
                ox = (sz - w) // 2
                oy = (sz - h) // 2
                canvas[oy:oy + h, ox:ox + w] = cell
                cell_lb = canvas
            else:
                cell_lb = cell

            results = analyzer.yolo_model(cell_lb, verbose=False)
            probs = results[0].probs
            top_idx = int(probs.top1)
            top_conf = float(probs.top1conf)
            cls_name = analyzer.yolo_classes[top_idx]
            row_str.append(f"{cls_name[:6]:6s}{top_conf:.2f}")

            # Schach-Letter für FEN
            if cls_name == "empty":
                board[rank_idx][file_idx] = "."
            else:
                parts = cls_name.split("_")
                if len(parts) == 2:
                    letter = PIECE_LETTER.get(parts[0], ".")
                    if parts[1] == "white":
                        letter = letter.upper()
                    board[rank_idx][file_idx] = letter

            # Overlay: Feld-Rechteck + Label
            color = (0, 200, 0) if top_conf > 0.5 else (0, 165, 255)
            cv2.rectangle(overlay, (sx1, sy1), (sx2, sy2), color, 1)
            cv2.putText(overlay, f"{cls_name}:{top_conf:.2f}",
                        (sx1 + 2, sy1 + 18), cv2.FONT_HERSHEY_SIMPLEX,
                        0.4, color, 1, cv2.LINE_AA)

            if save_crops:
                crop_path = os.path.join(out_dir, f"r{rank_idx}_f{file_idx}_{cls_name}_{top_conf:.2f}.png")
                cv2.imwrite(crop_path, cell_lb)

        print(" ".join(row_str))

    # FEN generieren (Rang 8 zuerst, Datei a nach h)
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
    print(f"\nFEN: {fen} w - - 0 1")

    base = os.path.basename(image_path)
    out_path = os.path.join(out_dir, f"overlay_{base}")
    cv2.imwrite(out_path, overlay)
    print(f"Overlay gespeichert: {out_path}")


def main():
    parser = argparse.ArgumentParser(description="YOLO Debug")
    parser.add_argument("--image", required=True, help="Screenshot-Pfad")
    parser.add_argument("--save-crops", action="store_true",
                        help="Speichere jeden Cell-Crop in debug_output/")
    parser.add_argument("--white-at-bottom", action="store_true", default=True)
    parser.add_argument("--black-at-bottom", dest="white_at_bottom", action="store_false")
    args = parser.parse_args()
    run_debug(args.image, save_crops=args.save_crops,
              white_at_bottom=args.white_at_bottom)


if __name__ == "__main__":
    main()
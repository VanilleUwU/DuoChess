"""
Manuelle Template-Erstellung: Pixel-perfect Figuren-Templates ausschneiden.

Features:
- Scrollrad-Zoom (NEAREST = pixel-scharf), Pan mit mittlerer/rechter Maustaste
- Live-Koordinaten-Anzeige
- Tastatur-Feinjustage
- Templates in Original-Aufloesung (unabhaengig von Zoom)
- Fuer jede Figur in weiss und schwarz: einmal auf hellem und einmal auf dunklem Feld

Templates: <piece>_<color>_<bg>.png  z.B. king_white_light.png, king_white_dark.png

Verwendung:
    python create_templates.py
    python create_templates.py --image path
    python create_templates.py --pieces K,Q,R,B,N,P
"""
import os
import sys
import argparse
import tkinter as tk
import tkinter.simpledialog
import tkinter.messagebox

from PIL import Image

import config
from adb_controller import ADBController
from image_viewer import BaseImageSelector

PIECE_NAMES = {
    "K": "king", "Q": "queen", "R": "rook",
    "B": "bishop", "N": "knight", "P": "pawn",
}
COLORS = ["white", "black"]
BGS = ["light", "dark"]


class TemplateApp(BaseImageSelector):
    def __init__(self, image_path, pieces):
        self.pieces = pieces
        self.queue = []
        for bg in BGS:
            for color in COLORS:
                for p in pieces:
                    self.queue.append((p, color, bg))
        self.idx = 0
        self.current_pts = []

        root = tk.Tk()
        root.title("AutoChess Template-Erstellung")
        root.geometry("1200x800")
        root.resizable(True, True)
        super().__init__(root, image_path, side_width=300)
        self._header = tk.Label(self.side, text="Templates", fg="white",
                                bg="#222", font=("Segoe UI", 14, "bold"))
        self._header.pack(pady=10, side=tk.TOP, before=self.info)
        root.mainloop()

    def _build_side_buttons(self):
        self.add_side_button("Rueckgaengig (Punkt)", self.undo)
        self.add_side_button("Diese Figur ueberspringen", self.skip)
        self.add_side_button("Neuer Screenshot", self.reshoot)
        self.add_side_button("Fertig / Beenden", self.finish)

    def current_item(self):
        if self.idx < len(self.queue):
            return self.queue[self.idx]
        return None

    def undo(self):
        if self.current_pts:
            self.current_pts.pop()
            self.redraw_overlays(self.canvas, self.zoom, self.view_x, self.view_y)
            self.update_side_info()

    def skip(self):
        self.current_pts = []
        self.idx += 1
        self.redraw_overlays(self.canvas, self.zoom, self.view_x, self.view_y)
        self.update_side_info()

    def reshoot(self):
        adb = ADBController()
        if not adb.devices():
            tkinter.messagebox.showwarning("ADB", "Kein Geraet gefunden.", parent=self.root)
            return
        path = adb.screenshot()
        self.replace_image(path)

    def finish(self):
        self.root.destroy()

    def save_template(self):
        ci = self.current_item()
        if not ci:
            return
        p, color, bg = ci
        (x1, y1), (x2, y2) = self.current_pts
        x1, x2 = sorted([x1, x2])
        y1, y2 = sorted([y1, y2])
        if x2 - x1 < 4 or y2 - y1 < 4:
            return
        crop = self.orig_img.crop((x1, y1, x2, y2))
        name = f"{PIECE_NAMES[p]}_{color}_{bg}.png"
        path = os.path.join(config.TEMPLATES_DIR, name)
        crop.save(path)
        print(f"Template gespeichert: {path} ({crop.width}x{crop.height})")

    def on_image_click(self, ox, oy):
        self.current_pts.append((ox, oy))
        if len(self.current_pts) == 2:
            self.save_template()
            self.current_pts = []
            self.idx += 1

    def on_motion(self, ox, oy):
        self.update_side_info()

    def nudge_last_point(self, dx, dy):
        if not self.current_pts:
            return
        i = len(self.current_pts) - 1
        x, y = self.current_pts[i]
        self.current_pts[i] = (max(0, min(self.orig_w - 1, x + dx)),
                               max(0, min(self.orig_h - 1, y + dy)))

    def update_side_info(self):
        lines = [f"Bild: {os.path.basename(self.image_path)}",
                 f"Original: {self.orig_w}x{self.orig_h}",
                 f"Zoom: {self.zoom:.2f}x",
                 ""]
        done = self.idx
        total = len(self.queue)
        lines.append(f"Fortschritt: {done}/{total}")
        ci = self.current_item()
        if ci:
            p, c, bg = ci
            lines.append(f"Aktuell: {PIECE_NAMES[p]} ({c}) auf {bg}em Feld")
            lines.append(">> 2 Klicks: links-oben, rechts-unten")
        else:
            lines.append("Alle Figuren erfasst!")
        lines.append("")
        lines.append("Punkte: " + str(self.current_pts))
        lines.append("")
        lines.append("Scrollrad = Zoom (pixel-scharf)")
        lines.append("Mittlere/Rechte Maustaste = Pan")
        lines.append("Pfeiltasten = 1px, Shift+Pfeil = 10px")
        self.info.config(text="\n".join(lines))

    def redraw_overlays(self, canvas, zoom, view_x, view_y):
        self.clear_overlays(canvas)
        if len(self.current_pts) == 1:
            x, y = self.current_pts[0]
            self.draw_point(canvas, x, y, color="cyan", r=4)
        elif len(self.current_pts) == 2:
            (x1, y1), (x2, y2) = self.current_pts
            self.draw_rect(canvas, x1, y1, x2, y2, color="cyan", w=2)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", help="Existierender Screenshot")
    parser.add_argument("--pieces", default="K,Q,R,B,N,P", help="Figuren (z.B. K,Q,R,B,N,P)")
    args = parser.parse_args()

    pieces = [p.strip().upper() for p in args.pieces.split(",") if p.strip()]
    for p in pieces:
        if p not in PIECE_NAMES:
            print(f"Unbekannte Figur: {p}")
            sys.exit(1)

    if args.image:
        path = args.image
    else:
        print("Mache Screenshot via ADB...")
        adb = ADBController()
        if not adb.devices():
            print("Kein ADB-Geraet. Nutze --image.")
            sys.exit(1)
        path = adb.screenshot()
        print(f"Screenshot: {path}")

    TemplateApp(path, pieces)


if __name__ == "__main__":
    main()
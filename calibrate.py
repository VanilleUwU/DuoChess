"""
Manuelle Kalibrierung: Pixel-perfect das Schachbrett auswaehlen.

Features:
- Scrollrad-Zoom, Pan mit mittlerer/rechter Maustaste
- Tastatur-Feinjustage: letzter Punkt pixel fuer pixel verschiebbar
- Original-Koordinaten werden gespeichert (unabhaengig von Zoom)

Verwendung:
    python calibrate.py
    python calibrate.py --image path
"""
import os
import sys
import json
import argparse
import tkinter as tk
import tkinter.simpledialog
import tkinter.messagebox

import config
from adb_controller import ADBController
from image_viewer import BaseImageSelector


class CalibrationApp(BaseImageSelector):
    def __init__(self, image_path):
        self.board_pts = []
        self.extra_pts = {}
        self.current_label = None

        root = tk.Tk()
        root.title("AutoChess Kalibrierung")
        root.geometry("1200x800")
        root.resizable(True, True)
        super().__init__(root, image_path, side_width=300)
        self._header = tk.Label(self.side, text="Kalibrierung", fg="white",
                                bg="#222", font=("Segoe UI", 14, "bold"))
        self._header.pack(pady=10, side=tk.TOP, before=self.info)
        root.mainloop()

    def _build_side_buttons(self):
        self.add_side_button("Board-Eckpunkte setzen", self.set_board)
        self.add_side_button("Extra-Punkt setzen", self.set_extra)
        self.add_side_button("Letzten Punkt rueckgaengig", self.undo)
        self.add_side_button("Neuer Screenshot", self.reshoot)
        self.add_side_button("Speichern", self.save)

    def set_board(self):
        self.current_label = "board"
        self.update_side_info()

    def set_extra(self):
        dlg = tkinter.simpledialog.askstring(
            "Extra-Punkt", "Name (z.B. promote_q):", parent=self.root)
        if dlg:
            self.current_label = dlg.strip()
            self.update_side_info()

    def undo(self):
        if self.board_pts:
            self.board_pts.pop()
        elif self.extra_pts:
            self.extra_pts.popitem()
        self.redraw_overlays(self.canvas, self.zoom, self.view_x, self.view_y)
        self.update_side_info()

    def reshoot(self):
        adb = ADBController()
        if not adb.devices():
            tkinter.messagebox.showwarning("ADB", "Kein Geraet gefunden.", parent=self.root)
            return
        path = adb.screenshot()
        self.replace_image(path)
        self.board_pts = []
        self.extra_pts = {}

    def save(self):
        if len(self.board_pts) != 2:
            tkinter.messagebox.showerror("Fehler", "Bitte genau 2 Board-Eckpunkte setzen.", parent=self.root)
            return
        (x1, y1), (x2, y2) = self.board_pts
        x1, x2 = sorted([x1, x2])
        y1, y2 = sorted([y1, y2])
        data = {
            "image": self.image_path,
            "screen_size": [self.orig_w, self.orig_h],
            "board": {"x1": x1, "y1": y1, "x2": x2, "y2": y2},
            "extra": self.extra_pts,
        }
        with open(config.CONFIG_FILE, "w") as f:
            json.dump(data, f, indent=2)
        tkinter.messagebox.showinfo("Gespeichert",
                                    f"Kalibrierung gespeichert:\n{config.CONFIG_FILE}",
                                    parent=self.root)
        self.root.destroy()

    def on_image_click(self, ox, oy):
        if self.current_label == "board":
            if len(self.board_pts) < 2:
                self.board_pts.append((ox, oy))
                if len(self.board_pts) == 2:
                    self.current_label = None
        elif self.current_label:
            self.extra_pts[self.current_label] = (ox, oy)
            self.current_label = None

    def on_motion(self, ox, oy):
        self.update_side_info()

    def _last_point(self):
        if self.board_pts:
            i = len(self.board_pts) - 1
            x, y = self.board_pts[i]
            def setter(nx, ny):
                self.board_pts[i] = (nx, ny)
            return (x, y, setter)
        if self.extra_pts:
            key = list(self.extra_pts.keys())[-1]
            x, y = self.extra_pts[key]
            def setter(nx, ny):
                self.extra_pts[key] = (nx, ny)
            return (x, y, setter)
        return None

    def nudge_last_point(self, dx, dy):
        lp = self._last_point()
        if not lp:
            return
        x, y, setter = lp
        setter(max(0, min(self.orig_w - 1, x + dx)),
               max(0, min(self.orig_h - 1, y + dy)))

    def update_side_info(self):
        lines = [f"Bild: {os.path.basename(self.image_path)}",
                 f"Original: {self.orig_w}x{self.orig_h}",
                 f"Zoom: {self.zoom:.2f}x",
                 "",
                 f"Board-Punkte: {len(self.board_pts)}/2"]
        for i, p in enumerate(self.board_pts):
            lines.append(f"  {i+1}: ({p[0]},{p[1]})")
        if self.extra_pts:
            lines.append("Extra-Punkte:")
            for k, v in self.extra_pts.items():
                lines.append(f"  {k}: ({v[0]},{v[1]})")
        lines.append("")
        lines.append("Scrollrad = Zoom")
        lines.append("Mittlere/Rechte Maustaste = Pan")
        lines.append("Pfeiltasten = 1px, Shift+Pfeil = 10px")
        lines.append("")
        if self.current_label == "board":
            lines.append(">> Klicke Eckpunkt des Bretts")
        elif self.current_label:
            lines.append(f">> Klicke Punkt: {self.current_label}")
        else:
            lines.append(">> Waehle eine Aktion links")
        self.info.config(text="\n".join(lines))

    def redraw_overlays(self, canvas, zoom, view_x, view_y):
        self.clear_overlays(canvas)
        if len(self.board_pts) == 1:
            x, y = self.board_pts[0]
            self.draw_point(canvas, x, y, color="lime", r=5)
        if len(self.board_pts) == 2:
            (x1, y1), (x2, y2) = self.board_pts
            self.draw_rect(canvas, x1, y1, x2, y2, color="lime", w=2)
        for k, (x, y) in self.extra_pts.items():
            self.draw_point(canvas, x, y, color="red", r=4)
            dx, dy = self._orig_to_display(x, y)
            canvas.create_text(dx, dy - 12, text=k, fill="red", tags="overlay")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", help="Existierender Screenshot statt ADB")
    args = parser.parse_args()

    if args.image:
        path = args.image
    else:
        print("Mache Screenshot via ADB...")
        adb = ADBController()
        if not adb.devices():
            print("Kein ADB-Geraet gefunden. Nutze --image oder schliesse Geraet an.")
            sys.exit(1)
        path = adb.screenshot()
        print(f"Screenshot: {path}")

    CalibrationApp(path)


if __name__ == "__main__":
    main()
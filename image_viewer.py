"""
Gemeinsamer Bild-Viewer mit:
- Scrollrad-Zoom mit NEAREST-Interpolation (pixel-scharf bei Vergroesserung)
- Pan mit mittlerer/rechter Maustaste
- Live-Koordinaten-Anzeige (original Pixel)
- Tastatur-Feinjustage
"""
import tkinter as tk
from PIL import Image, ImageTk


class BaseImageSelector:
    NUDGE_STEP = 1
    MIN_ZOOM = 0.1
    MAX_ZOOM = 16.0

    def __init__(self, root, image_path, side_width=300):
        self.root = root
        self.image_path = image_path
        self.orig_img = Image.open(image_path)
        self.orig_w, self.orig_h = self.orig_img.size

        self.zoom = 1.0
        self.view_x = 0.0
        self.view_y = 0.0
        self.disp_img = None
        self.tk_img = None
        self._drag_start = None

        self.side = tk.Frame(self.root, width=side_width, bg="#222")
        self.side.pack(side=tk.LEFT, fill=tk.Y)
        self.info = tk.Label(self.side, text="", fg="#eee", bg="#222",
                             justify=tk.LEFT, wraplength=side_width - 20)
        self.info.pack(pady=5, padx=5, fill=tk.X)
        self._build_side_buttons()

        self.canvas = tk.Canvas(self.root, bg="#000", highlightthickness=0)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<Button-2>", self._on_pan_start)
        self.canvas.bind("<Button-3>", self._on_pan_start)
        self.canvas.bind("<B2-Motion>", self._on_pan_drag)
        self.canvas.bind("<B3-Motion>", self._on_pan_drag)
        self.canvas.bind("<B1-Motion>", self._on_drag_left)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<ButtonRelease-2>", self._on_release)
        self.canvas.bind("<ButtonRelease-3>", self._on_release)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Button-4>", lambda e: self._on_wheel(e, 1))
        self.canvas.bind("<Button-5>", lambda e: self._on_wheel(e, -1))
        self.canvas.bind("<Configure>", lambda e: self._render())
        self.canvas.bind("<Motion>", self._on_motion)

        self.root.bind("<Left>", lambda e: self._nudge(-1, 0))
        self.root.bind("<Right>", lambda e: self._nudge(1, 0))
        self.root.bind("<Up>", lambda e: self._nudge(0, -1))
        self.root.bind("<Down>", lambda e: self._nudge(0, 1))
        self.root.bind("<Shift-Left>", lambda e: self._nudge(-10, 0))
        self.root.bind("<Shift-Right>", lambda e: self._nudge(10, 0))
        self.root.bind("<Shift-Up>", lambda e: self._nudge(0, -10))
        self.root.bind("<Shift-Down>", lambda e: self._nudge(0, 10))

        self._fit_to_window()
        self.update_side_info()

    def _build_side_buttons(self):
        pass

    def add_side_button(self, text, command):
        b = tk.Button(self.side, text=text, command=command)
        b.pack(fill=tk.X, padx=5, pady=2)
        return b

    def _fit_to_window(self):
        cw = max(200, self.canvas.winfo_width() - 4)
        ch = max(200, self.canvas.winfo_height() - 4)
        sx = cw / self.orig_w
        sy = ch / self.orig_h
        self.zoom = min(sx, sy, 1.0)
        self.view_x = 0
        self.view_y = 0
        self._render()

    def _render(self):
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        z = self.zoom
        vx = int(self.view_x)
        vy = int(self.view_y)
        vw = max(1, min(self.orig_w - vx, int(cw / z) + 2))
        vh = max(1, min(self.orig_h - vy, int(ch / z) + 2))
        crop = self.orig_img.crop((vx, vy, vx + vw, vy + vh))
        dw = int(vw * z)
        dh = int(vh * z)
        if z >= 1.0:
            self.disp_img = crop.resize((dw, dh), Image.NEAREST)
        else:
            self.disp_img = crop.resize((dw, dh), Image.LANCZOS)
        self.tk_img = ImageTk.PhotoImage(self.disp_img)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor=tk.NW, image=self.tk_img)
        self.redraw_overlays(self.canvas, self.zoom, self.view_x, self.view_y)
        self.update_side_info()

    def _display_to_orig(self, cx, cy):
        ox = self.view_x + cx / self.zoom
        oy = self.view_y + cy / self.zoom
        ox = max(0, min(self.orig_w - 1, int(ox)))
        oy = max(0, min(self.orig_h - 1, int(oy)))
        return ox, oy

    def _orig_to_display(self, ox, oy):
        dx = (ox - self.view_x) * self.zoom
        dy = (oy - self.view_y) * self.zoom
        return dx, dy

    def _on_click(self, event):
        if event.state & 0x1:
            self._drag_start = (event.x, event.y, self.view_x, self.view_y)
            return
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        ox, oy = self._display_to_orig(cx, cy)
        self.on_image_click(ox, oy)
        self.redraw_overlays(self.canvas, self.zoom, self.view_x, self.view_y)
        self.update_side_info()

    def _on_drag_left(self, event):
        if self._drag_start is None:
            return
        sx, sy, vx0, vy0 = self._drag_start
        self.view_x = vx0 - (event.x - sx) / self.zoom
        self.view_y = vy0 - (event.y - sy) / self.zoom
        self._clamp_view()
        self._render()

    def _on_pan_start(self, event):
        self._drag_start = (event.x, event.y, self.view_x, self.view_y)

    def _on_pan_drag(self, event):
        if self._drag_start is None:
            return
        sx, sy, vx0, vy0 = self._drag_start
        self.view_x = vx0 - (event.x - sx) / self.zoom
        self.view_y = vy0 - (event.y - sy) / self.zoom
        self._clamp_view()
        self._render()

    def _on_release(self, _event):
        self._drag_start = None

    def _on_wheel(self, event, direction=None):
        if direction is None:
            direction = 1 if event.delta > 0 else -1
        factor = 1.5 if direction > 0 else 1/1.5
        new_zoom = max(self.MIN_ZOOM, min(self.MAX_ZOOM, self.zoom * factor))
        if new_zoom == self.zoom:
            return
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        ox, oy = self._display_to_orig(cx, cy)
        self.zoom = new_zoom
        self.view_x = ox - cx / self.zoom
        self.view_y = oy - cy / self.zoom
        self._clamp_view()
        self._render()

    def _on_motion(self, event):
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        ox, oy = self._display_to_orig(cx, cy)
        self.on_motion(ox, oy)
        self.canvas.delete("coord")
        self.canvas.create_text(5, 5, anchor=tk.NW,
                                text=f"({ox},{oy})  zoom={self.zoom:.1f}x",
                                fill="#ffff00", font=("Consolas", 10), tags="coord")

    def _clamp_view(self):
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        vis_w = cw / self.zoom
        vis_h = ch / self.zoom
        if vis_w >= self.orig_w:
            self.view_x = (self.orig_w - vis_w) / 2
        else:
            self.view_x = max(0, min(self.orig_w - vis_w, self.view_x))
        if vis_h >= self.orig_h:
            self.view_y = (self.orig_h - vis_h) / 2
        else:
            self.view_y = max(0, min(self.orig_h - vis_h, self.view_y))

    def _nudge(self, dx, dy):
        self.nudge_last_point(dx * self.NUDGE_STEP, dy * self.NUDGE_STEP)
        self.redraw_overlays(self.canvas, self.zoom, self.view_x, self.view_y)
        self.update_side_info()

    def on_image_click(self, ox, oy):
        raise NotImplementedError

    def on_motion(self, ox, oy):
        pass

    def update_side_info(self):
        pass

    def redraw_overlays(self, canvas, zoom, view_x, view_y):
        pass

    def nudge_last_point(self, dx, dy):
        pass

    def draw_point(self, canvas, ox, oy, color="lime", r=4):
        dx, dy = self._orig_to_display(ox, oy)
        canvas.create_oval(dx - r, dy - r, dx + r, dy + r,
                           outline=color, width=2, tags="overlay")

    def draw_rect(self, canvas, ox1, oy1, ox2, oy2, color="lime", w=2):
        dx1, dy1 = self._orig_to_display(ox1, oy1)
        dx2, dy2 = self._orig_to_display(ox2, oy2)
        canvas.create_rectangle(dx1, dy1, dx2, dy2,
                                outline=color, width=w, tags="overlay")

    def clear_overlays(self, canvas):
        canvas.delete("overlay")

    def replace_image(self, new_path):
        self.image_path = new_path
        self.orig_img = Image.open(new_path)
        self.orig_w, self.orig_h = self.orig_img.size
        self._fit_to_window()
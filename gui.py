"""
DuoChess GUI: Steuert alle Tools und den Bot in einem Fenster.

Features:
- Setup-Buttons: Kalibrierung, Templates erstellen, YOLO trainieren
- Bot-Steuerung: Start/Stop, Mode (YOLO/Template), Dry-Run, Debug
- Parameter: Depth, Movetime, Poll-Interval, Tap-Delay
- Live-Log-Ausgabe
- ADB-Verbindungs-Status

Verwendung:
    python gui.py
"""
import os
import sys
import threading
import subprocess
import tkinter as tk
from tkinter import ttk, scrolledtext


class DuoChessGUI:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("DuoChess Control Center")
        self.root.geometry("900x700")
        self.root.minsize(700, 550)
        self.root.configure(bg="#1e1e1e")

        self.bot_process = None
        self.bot_thread = None
        self._build_ui()
        self._check_adb()

    def _build_ui(self):
        # --- Style ---
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#1e1e1e")
        style.configure("TLabel", background="#1e1e1e", foreground="#eee",
                        font=("Segoe UI", 10))
        style.configure("TButton", font=("Segoe UI", 10), padding=6)
        style.configure("Header.TLabel", font=("Segoe UI", 14, "bold"),
                        foreground="#4ec9b0", background="#1e1e1e")
        style.configure("Status.TLabel", foreground="#888", background="#1e1e1e",
                        font=("Segoe UI", 9))

        # --- Top: Title ---
        top = ttk.Frame(self.root)
        top.pack(fill=tk.X, padx=10, pady=(10, 5))
        ttk.Label(top, text="DuoChess Control Center", style="Header.TLabel").pack(side=tk.LEFT)

        self.adb_status = ttk.Label(top, text="", style="Status.TLabel")
        self.adb_status.pack(side=tk.RIGHT)

        # --- Main Content ---
        main = ttk.Frame(self.root)
        main.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # --- Left Panel: Setup + Bot ---
        left = ttk.Frame(main)
        left.pack(side=tk.LEFT, fill=tk.Y)

        # === Setup Section ===
        ttk.Label(left, text="Setup", style="Header.TLabel").pack(anchor=tk.W, pady=(0, 5))

        self._setup_btns = []
        for label, cmd in [
            ("1. Kalibrierung", "calibrate.py"),
            ("2. Templates erstellen", "create_templates.py"),
            ("3. YOLO trainieren", "train_yolo.py"),
            ("4. Stockfish herunterladen", "download_stockfish.py"),
            ("5. YOLO debug (Screenshot)", None),
        ]:
            b = ttk.Button(left, text=label,
                           command=lambda c=cmd: self._run_setup(c))
            b.pack(fill=tk.X, pady=2)
            self._setup_btns.append(b)

        ttk.Separator(left).pack(fill=tk.X, pady=8)

        # === Bot Section ===
        ttk.Label(left, text="Bot-Steuerung", style="Header.TLabel").pack(anchor=tk.W, pady=(0, 5))

        # Start / Stop
        btn_frame = ttk.Frame(left)
        btn_frame.pack(fill=tk.X, pady=2)
        self.btn_start = ttk.Button(btn_frame, text="Bot starten", command=self._start_bot)
        self.btn_start.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 2))
        self.btn_stop = ttk.Button(btn_frame, text="Stop", command=self._stop_bot,
                                   state=tk.DISABLED)
        self.btn_stop.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(2, 0))

        # Mode
        mode_frame = ttk.Frame(left)
        mode_frame.pack(fill=tk.X, pady=4)
        ttk.Label(mode_frame, text="Erkennung:").pack(side=tk.LEFT)
        self.mode_var = tk.StringVar(value="yolo")
        ttk.Radiobutton(mode_frame, text="YOLO", variable=self.mode_var,
                        value="yolo").pack(side=tk.LEFT, padx=(10, 0))
        ttk.Radiobutton(mode_frame, text="Template", variable=self.mode_var,
                        value="template").pack(side=tk.LEFT, padx=(10, 0))

        # Checkboxes
        for text, var_name in [("Dry-Run (kein Tap)", "dry_run"),
                               ("Debug-Output", "debug"),
                               ("Einmal ausführen", "once")]:
            var = tk.BooleanVar()
            setattr(self, f"_{var_name}_var", var)
            ttk.Checkbutton(left, text=text, variable=var).pack(fill=tk.X, pady=1)

        ttk.Separator(left).pack(fill=tk.X, pady=8)

        # === Parameter ===
        ttk.Label(left, text="Parameter", style="Header.TLabel").pack(anchor=tk.W, pady=(0, 5))

        self._params = {}
        for label, var_name, default, fmt in [
            ("Stockfish Depth", "depth", 20, "int"),
            ("Movetime (ms)", "movetime", 3000, "int"),
            ("Poll-Interval (s)", "poll", 2.0, "float"),
            ("Tap-Delay (s)", "tap_delay", 0.5, "float"),
        ]:
            row = ttk.Frame(left)
            row.pack(fill=tk.X, pady=1)
            ttk.Label(row, text=label, width=18).pack(side=tk.LEFT)
            var = tk.StringVar(value=str(default))
            setattr(self, f"_param_{var_name}", var)
            ttk.Entry(row, textvariable=var, width=10).pack(side=tk.RIGHT)

        ttk.Separator(left).pack(fill=tk.X, pady=8)

        # === Actions ===
        ttk.Label(left, text="Aktionen", style="Header.TLabel").pack(anchor=tk.W, pady=(0, 5))
        ttk.Button(left, text="Screenshot testen", command=self._test_screenshot).pack(fill=tk.X, pady=2)
        ttk.Button(left, text="Log loeschen", command=self._clear_log).pack(fill=tk.X, pady=2)

        # --- Right Panel: Log ---
        right = ttk.Frame(main)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(10, 0))

        ttk.Label(right, text="Log-Ausgabe", style="Header.TLabel").pack(anchor=tk.W, pady=(0, 5))
        self.log = scrolledtext.ScrolledText(right, bg="#0c0c0c", fg="#c0c0c0",
                                             font=("Consolas", 10), wrap=tk.WORD,
                                             state=tk.DISABLED)
        self.log.pack(fill=tk.BOTH, expand=True)

    def _check_adb(self):
        """ADB-Geraete-Status pruefen."""
        try:
            from adb_controller import ADBController
            devs = ADBController().devices()
            if devs:
                self.adb_status.config(text=f"ADB: {len(devs)} Geraet(e) verbunden",
                                       foreground="#4ec9b0")
            else:
                self.adb_status.config(text="ADB: kein Geraet", foreground="#f44747")
        except Exception:
            self.adb_status.config(text="ADB: nicht verfuegbar", foreground="#f44747")

    def _write_log(self, text):
        self.log.config(state=tk.NORMAL)
        self.log.insert(tk.END, text + "\n")
        self.log.see(tk.END)
        self.log.config(state=tk.DISABLED)

    def _clear_log(self):
        self.log.config(state=tk.NORMAL)
        self.log.delete("1.0", tk.END)
        self.log.config(state=tk.DISABLED)

    def _run_setup(self, script):
        """Fuehrt ein Setup-Script als externen Prozess aus."""
        if script is None:
            # Debug: neuesten Screenshot testen
            self._run_debug()
            return

        path = os.path.join(os.path.dirname(__file__), script)
        self._write_log(f">>> Starte {script}...")
        self._write_log("    (Script laeuft in separatem Fenster)")
        try:
            subprocess.Popen([sys.executable, path])
        except Exception as e:
            self._write_log(f"Fehler: {e}")

    def _run_debug(self):
        """Fuehrt debug_yolo.py auf dem neuesten Screenshot aus."""
        import config
        shots = [f for f in os.listdir(config.SCREENSHOTS_DIR) if f.endswith(".png")]
        if not shots:
            self._write_log("Keine Screenshots gefunden.")
            return
        shots.sort()
        latest = os.path.join(config.SCREENSHOTS_DIR, shots[-1])
        self._write_log(f">>> Debug YOLO auf {shots[-1]}...")
        try:
            subprocess.Popen([sys.executable, "debug_yolo.py", "--image", latest])
        except Exception as e:
            self._write_log(f"Fehler: {e}")

    def _test_screenshot(self):
        """Macht einen Screenshot und zeigt ihn an."""
        try:
            from adb_controller import ADBController
            adb = ADBController()
            if not adb.devices():
                self._write_log("Kein ADB-Geraet verbunden.")
                return
            path = adb.screenshot()
            self._write_log(f"Screenshot: {path}")
            subprocess.Popen(["explorer", os.path.dirname(path)])
        except Exception as e:
            self._write_log(f"Fehler: {e}")

    def _start_bot(self):
        """Startet den Bot als Hintergrund-Thread."""
        if self.bot_process and self.bot_process.poll() is None:
            self._write_log("Bot laeuft bereits.")
            return

        # Parameter sammeln
        cmd = [sys.executable, "chess_bot.py"]
        if self.mode_var.get() == "yolo":
            cmd.append("--yolo")
        if self._dry_run_var.get():
            cmd.append("--dry-run")
        if self._debug_var.get():
            cmd.append("--debug")
        if self._once_var.get():
            cmd.append("--once")

        try:
            depth = int(self._param_depth.get())
            movetime = int(self._param_movetime.get())
            poll = float(self._param_poll.get())
            tap_delay = float(self._param_tap_delay.get())
            cmd += ["--depth", str(depth), "--movetime", str(movetime),
                    "--poll", str(poll), "--tap-delay", str(tap_delay)]
        except ValueError as e:
            self._write_log(f"Ungueltiger Parameter: {e}")
            return

        self._write_log(f">>> Bot starten: {' '.join(cmd[1:])}")

        self.btn_start.config(state=tk.DISABLED)
        self.btn_stop.config(state=tk.NORMAL)
        self._set_setup_buttons(tk.DISABLED)

        self.bot_process = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, cwd=os.path.dirname(__file__),
            encoding="utf-8", errors="replace",
        )
        self.bot_thread = threading.Thread(target=self._read_bot_output, daemon=True)
        self.bot_thread.start()

    def _read_bot_output(self):
        """Liest Bot-Output und schreibt ins Log."""
        try:
            for line in self.bot_process.stdout:
                line = line.rstrip()
                if line:
                    self.root.after(0, self._write_log, line)
        except Exception:
            pass
        finally:
            self.root.after(0, self._bot_finished)

    def _bot_finished(self):
        """Wird aufgerufen wenn der Bot-Prozess beendet ist."""
        code = self.bot_process.returncode if self.bot_process else -1
        self._write_log(f">>> Bot beendet (Code: {code})")
        self.btn_start.config(state=tk.NORMAL)
        self.btn_stop.config(state=tk.DISABLED)
        self._set_setup_buttons(tk.NORMAL)

    def _stop_bot(self):
        """Stoppt den laufenden Bot."""
        if self.bot_process and self.bot_process.poll() is None:
            self._write_log(">>> Stoppe Bot...")
            self.bot_process.terminate()
            try:
                self.bot_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.bot_process.kill()
            self._bot_finished()

    def _set_setup_buttons(self, state):
        for b in self._setup_btns:
            b.config(state=state)

    def run(self):
        self.root.mainloop()


def main():
    app = DuoChessGUI()
    app.run()


if __name__ == "__main__":
    main()
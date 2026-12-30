"""
Stockfish-Wrapper: Startet die Engine als Prozess und kommuniziert via UCI.

Standardmaessig auf maximale Spielstaerke konfiguriert:
- Skill Level 20 (Maximum)
- Threads: alle CPU-Kerne
- Hash: 256 MB Transpositionstabelle
- MultiPV: 1 (nur bester Zug)
"""
import os
import json
import subprocess
import threading
import multiprocessing

import config


class StockfishEngine:
    def __init__(self, path: str = None, depth: int = 20, movetime_ms: int = 3000):
        if path is None:
            cfg = config.ENGINE_PATH_FILE
            if os.path.exists(cfg):
                with open(cfg) as f:
                    path = json.load(f).get("stockfish_path")
        if not path or not os.path.exists(path):
            raise RuntimeError("Stockfish-Pfad nicht gefunden. Erst download_stockfish.py ausfuehren.")
        self.path = path
        self.depth = depth
        self.movetime_ms = movetime_ms

        self.proc = subprocess.Popen(
            [path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            universal_newlines=True,
        )
        try:
            self._initialize_uci()
        except BaseException:
            self.quit()
            raise

    def _initialize_uci(self):
        self._send("uci")
        self._wait_for("uciok")

        # --- Maximale Spielstaerke konfigurieren ---
        threads = multiprocessing.cpu_count()
        self.set_option("Threads", threads)
        self.set_option("Hash", 256)
        self.set_option("Skill Level", 20)
        # Keine Einschraenkung der Spielstaerke
        self.set_option("UCI_LimitStrength", "false")
        # MultiPV = 1: nur den besten Zug berechnen (schneller + staerker)
        self.set_option("MultiPV", 1)
        print(f"Stockfish konfiguriert: Threads={threads}, Hash=256MB, "
              f"Skill=20, Depth={self.depth}, Movetime={self.movetime_ms}ms")

        self._send("isready")
        self._wait_for("readyok")
        self._send("ucinewgame")

    def _send(self, cmd: str):
        self.proc.stdin.write(cmd + "\n")
        self.proc.stdin.flush()

    def _readline(self, timeout: float = 5.0):
        result = {"line": None}
        def reader():
            result["line"] = self.proc.stdout.readline()
        t = threading.Thread(target=reader, daemon=True)
        t.start()
        t.join(timeout)
        line = result["line"]
        if line == "":
            raise RuntimeError("Stockfish-Ausgabe unerwartet beendet (EOF)")
        return None if line is None else line.rstrip("\n")

    def _wait_for(self, token: str):
        while True:
            line = self._readline()
            if line is None:
                raise RuntimeError("Stockfish Antwort-Timeout")
            if token in line:
                return

    def set_option(self, name: str, value):
        self._send(f"setoption name {name} value {value}")

    def best_move(self, fen: str) -> str:
        self._send(f"position fen {fen}")
        if self.movetime_ms:
            self._send(f"go movetime {self.movetime_ms}")
        else:
            self._send(f"go depth {self.depth}")
        best = None
        wait = max(5.0, self.movetime_ms / 1000.0 + 5.0) if self.movetime_ms else 60.0
        while True:
            line = self._readline(timeout=wait)
            if line is None:
                break
            if line.startswith("bestmove"):
                parts = line.split()
                best = parts[1] if len(parts) > 1 else "0000"
                break
        return best or "0000"

    def quit(self):
        try:
            self._send("quit")
            self.proc.wait(timeout=3)
        except Exception:
            self.proc.kill()
            self.proc.wait()
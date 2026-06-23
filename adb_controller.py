"""ADB-Steuerung für Android-Geräte: Screenshots und Touch-Input."""
import os
import subprocess
import time

import config


class ADBController:
    def __init__(self, serial: str = None):
        self.serial = serial
        self.base_cmd = ["adb"]
        if serial:
            self.base_cmd += ["-s", serial]

    def _run(self, args: list, timeout: float = 30) -> str:
        cmd = self.base_cmd + args
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if r.returncode != 0:
            raise RuntimeError(f"ADB-Fehler ({' '.join(cmd)}): {r.stderr.strip()}")
        return r.stdout.strip()

    def devices(self) -> list:
        out = self._run(["devices"])
        devs = []
        for line in out.splitlines()[1:]:
            parts = line.split()
            if len(parts) >= 2 and parts[1] == "device":
                devs.append(parts[0])
        return devs

    def screenshot(self, save_path: str = None) -> str:
        if save_path is None:
            save_path = os.path.join(config.SCREENSHOTS_DIR, f"shot_{int(time.time()*1000)}.png")
        remote = "/sdcard/autochess_shot.png"
        self._run(["shell", "screencap", "-p", remote], timeout=20)
        self._run(["pull", remote, save_path], timeout=30)
        self._run(["shell", "rm", remote], timeout=10)
        return save_path

    def tap(self, x: int, y: int):
        self._run(["shell", "input", "tap", str(x), str(y)], timeout=10)

    def swipe(self, x1: int, y1: int, x2: int, y2: int, ms: int = 150):
        self._run(["shell", "input", "swipe", str(x1), str(y1), str(x2), str(y2), str(ms)], timeout=15)

    def input_text(self, text: str):
        self._run(["shell", "input", "text", text], timeout=10)

    def keyevent(self, code: int):
        self._run(["shell", "input", "keyevent", str(code)], timeout=10)

    def screen_size(self) -> tuple:
        out = self._run(["shell", "wm", "size"], timeout=10)
        try:
            size = out.split(":")[-1].strip().split("x")
            return int(size[0]), int(size[1])
        except Exception:
            return 0, 0
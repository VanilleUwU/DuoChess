"""
DuoChess Bot: Hauptsteuerung.

Einfache Bedienung:
    python chess_bot.py
    python chess_bot.py --yolo

Deine Figuren sind IMMER unten im Bild. Die Farbe (weiss/schwarz) wird
automatisch erkannt. Das Zugrecht ergibt sich aus der Brettstellung:
- Wenn du Weiss spielst: Startposition = dein Zug (sofort)
- Wenn du Schwarz spielst: warte bis Weiss gezogen hat, dann dein Zug
- Nach deinem Zug: warte bis Gegner gezogen hat, dann wieder dein Zug
"""
import json
import time
import argparse
import chess

import config
from adb_controller import ADBController
from board_analyzer import BoardAnalyzer, load_board_state
from stockfish_wrapper import StockfishEngine

STARTPOS = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"


class ChessBot:
    def __init__(self, depth=15, movetime_ms=1500,
                 poll_interval=2.0, promote_to="q", dry_run=False,
                 debug=False, use_yolo=False, tap_delay=0.5):
        self.poll_interval = poll_interval
        self.promote_to = promote_to.lower()
        self.dry_run = dry_run
        self.debug = debug
        self.use_yolo = use_yolo
        self.tap_delay = tap_delay

        self.adb = ADBController()
        self.analyzer = BoardAnalyzer(use_yolo=use_yolo)
        self.engine = StockfishEngine(depth=depth, movetime_ms=movetime_ms)

        with open(config.CONFIG_FILE) as f:
            self.calib = json.load(f)
        b = self.calib["board"]
        self.board_rect = (b["x1"], b["y1"], b["x2"], b["y2"])

        # Wird nach Farberkennung gesetzt:
        # white_at_bottom=True wenn ich Weiss spiele (meine Seite = Rang 1)
        # white_at_bottom=False wenn ich Schwarz spiele (meine Seite = Rang 8)
        self.white_at_bottom = None

        # Brett-Gedaechtnis und Zugrecht
        self.last_board_fen = None
        self.color = None
        self.my_turn = None

    def _square_center(self, square):
        x0, y0, x1, y1 = self.board_rect
        cell_w = (x1 - x0) / 8.0
        cell_h = (y1 - y0) / 8.0
        file_idx = chess.square_file(square)
        rank_idx = chess.square_rank(square)
        if self.white_at_bottom:
            # Weiss unten: Rang 1 unten, Datei a links
            px = x0 + (file_idx + 0.5) * cell_w
            py = y0 + (7 - rank_idx + 0.5) * cell_h
        else:
            # Schwarz unten: Rang 8 unten, Datei a rechts (gespiegelt)
            px = x0 + (7 - file_idx + 0.5) * cell_w
            py = y0 + (rank_idx + 0.5) * cell_h
        return int(px), int(py)

    def perform_move(self, move):
        from_sq = move.from_square
        to_sq = move.to_square
        fx, fy = self._square_center(from_sq)
        tx, ty = self._square_center(to_sq)
        print(f"Zug: {move.uci()}  von ({fx},{fy}) nach ({tx},{ty})")
        if self.dry_run:
            return
        print(f"  Tap 1: ({fx},{fy})")
        self.adb.tap(fx, fy)
        time.sleep(self.tap_delay)
        print(f"  Tap 2: ({tx},{ty})")
        self.adb.tap(tx, ty)
        time.sleep(self.tap_delay)
        if move.promotion:
            extra = self.calib.get("extra", {})
            key = f"promote_{self.promote_to}"
            if key in extra:
                px, py = extra[key]
                time.sleep(0.4)
                self.adb.tap(px, py)
                print(f"  Promotion-Tap: {key} ({px},{py})")

    def _detect_color_from_screen(self, image_path):
        """Schnelle Farberkennung direkt vom Bildschirm.
        Schaut auf die unteren 2 Reihen und zaehlt weisse/schwarze Figuren.
        """
        import cv2
        import numpy as np
        from board_analyzer import YOLO_MODEL_PATH
        from ultralytics import YOLO

        img = cv2.imread(image_path, cv2.IMREAD_COLOR)
        if img is None:
            return "white"

        x0, y0, x1, y1 = self.board_rect
        cell_w = (x1 - x0) / 8.0
        cell_h = (y1 - y0) / 8.0
        pad = int(min(cell_w, cell_h) * 0.05)

        model = YOLO(YOLO_MODEL_PATH)

        white_count = 0
        black_count = 0
        # Untere 2 Reihen (vis_row 6 und 7)
        for vis_row in (6, 7):
            for vis_col in range(8):
                sx1 = int(x0 + vis_col * cell_w) + pad
                sy1 = int(y0 + vis_row * cell_h) + pad
                sx2 = int(x0 + (vis_col + 1) * cell_w) - pad
                sy2 = int(y0 + (vis_row + 1) * cell_h) - pad
                cell = img[sy1:sy2, sx1:sx2]
                if cell.size == 0:
                    continue
                # Letterbox
                h, w = cell.shape[:2]
                if h != w:
                    sz = max(h, w)
                    canvas = np.full((sz, sz, 3), 128, dtype=np.uint8)
                    canvas[(sz - h) // 2:(sz - h) // 2 + h,
                           (sz - w) // 2:(sz - w) // 2 + w] = cell
                    cell = canvas
                results = model(cell, verbose=False)
                probs = results[0].probs
                if probs is None:
                    continue
                cls_name = model.names[int(probs.top1)]
                if "_white" in cls_name:
                    white_count += 1
                elif "_black" in cls_name:
                    black_count += 1

        print(f"  Farberkennung: weiss={white_count}, schwarz={black_count}")
        return "white" if white_count >= black_count else "black"

    def run_once(self):
        shot = self.adb.screenshot()
        print(f"Screenshot: {shot}")

        # Farbe beim ersten Tick erkennen
        if self.color is None:
            self.color = self._detect_color_from_screen(shot)
            self.white_at_bottom = (self.color == "white")
            print(f"Ich spiele {self.color.upper()} (white_at_bottom={self.white_at_bottom})")

        board, fen = load_board_state(shot, white_at_bottom=self.white_at_bottom,
                                      debug=self.debug, use_yolo=self.use_yolo)
        if board is None:
            print(f"Board-Erkennung fehlgeschlagen. FEN: {fen}")
            return None

        print(f"FEN: {board.fen()}")

        current_pos = board.fen().split()[0]

        # Brett-Gedaechtnis: unverändert -> warten
        if self.last_board_fen == current_pos:
            print("Brett unverändert - warte.")
            return None

        print(board)
        self.last_board_fen = current_pos

        # Zugrecht beim ersten Tick bestimmen
        if self.my_turn is None:
            if self.color == "white":
                self.my_turn = True
                print("Mein Zug (Weiss faengt an).")
            else:
                # Schwarz: ist es noch Startposition oder hat Weiss gezogen?
                if current_pos == STARTPOS:
                    self.my_turn = False
                    print("Warte auf Weiss.")
                    return None
                else:
                    self.my_turn = True
                    print("Weiss hat schon gezogen - mein Zug.")
        else:
            # Farbe schon erkannt, Brett hat sich geaendert
            if not self.my_turn:
                print("Gegner hat gezogen - mein Zug.")
                self.my_turn = True

        # Zugrecht in FEN korrigieren fuer Stockfish
        turn_char = "w" if self.color == "white" else "b"
        parts = board.fen().split()
        parts[1] = turn_char
        stockfish_fen = " ".join(parts)
        print(f"Stockfish-FEN (Zugrecht={turn_char}): {stockfish_fen}")

        try:
            move_uci = self.engine.best_move(stockfish_fen)
        except Exception as e:
            print(f"Stockfish-Fehler: {e}")
            return None
        if not move_uci or move_uci == "0000":
            print("Kein Zug von Stockfish (Spiel vorbei?).")
            return None
        move = chess.Move.from_uci(move_uci)

        try:
            board_check = chess.Board(fen=stockfish_fen)
        except Exception:
            board_check = board
        if move not in board_check.legal_moves:
            print(f"Stockfish-Zug {move_uci} nicht legal.")
            return None
        self.perform_move(move)

        # Post-Zug-Stellung als Gedächtnis, auf Gegner warten
        board_check.push(move)
        self.last_board_fen = board_check.fen().split()[0]
        self.my_turn = False
        print("Zug ausgeführt - warte auf Gegner.")
        return move

    def run_loop(self, max_moves=None):
        mode = "YOLO" if self.use_yolo else "Template"
        print(f"ChessBot gestartet (Mode: {mode}). Ctrl+C zum Abbrechen.")
        moves = 0
        try:
            while True:
                if max_moves is not None and moves >= max_moves:
                    break
                try:
                    mv = self.run_once()
                    if mv:
                        moves += 1
                except Exception as e:
                    print(f"Fehler im Loop: {e}")
                time.sleep(self.poll_interval)
        except KeyboardInterrupt:
            print("\nAbgebrochen.")
        finally:
            self.engine.quit()


def main():
    parser = argparse.ArgumentParser(description="DuoChess Bot")
    parser.add_argument("--depth", type=int, default=15)
    parser.add_argument("--movetime", type=int, default=1500)
    parser.add_argument("--poll", type=float, default=2.0)
    parser.add_argument("--promote", default="q")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--max-moves", type=int, default=None)
    parser.add_argument("--debug", action="store_true")
    parser.add_argument("--yolo", action="store_true")
    parser.add_argument("--tap-delay", type=float, default=0.5)
    args = parser.parse_args()

    bot = ChessBot(
        depth=args.depth, movetime_ms=args.movetime,
        poll_interval=args.poll, promote_to=args.promote,
        dry_run=args.dry_run, debug=args.debug, use_yolo=args.yolo,
        tap_delay=args.tap_delay,
    )
    if args.once:
        try:
            bot.run_once()
        finally:
            bot.engine.quit()
    else:
        bot.run_loop(max_moves=args.max_moves)


if __name__ == "__main__":
    main()
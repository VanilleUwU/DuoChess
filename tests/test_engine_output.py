"""Offline UCI lifecycle checks: no Stockfish, ADB, downloads or socket access."""
import importlib.util
import io
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch

SOURCE = Path(__file__).resolve().parents[1] / "stockfish_wrapper.py"
spec = importlib.util.spec_from_file_location("offline_stockfish_wrapper", SOURCE)
wrapper = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"config": types.SimpleNamespace()}):
    spec.loader.exec_module(wrapper)


class EngineOutputTests(unittest.TestCase):
    def make_engine(self):
        engine = wrapper.StockfishEngine.__new__(wrapper.StockfishEngine)
        engine.proc = Mock()
        engine.movetime_ms = 100
        return engine

    def test_blank_line_is_not_eof(self):
        engine = self.make_engine()
        engine.proc.stdout = io.StringIO("\nuciok\n")
        engine._wait_for("uciok")
        with self.assertRaisesRegex(RuntimeError, "EOF"):
            engine._readline()

    def test_working_protocol_preserves_handshake_and_move(self):
        process = Mock()
        process.stdout = io.StringIO("\nuciok\nreadyok\ninfo depth 3\nbestmove e2e4\n")
        with patch.object(wrapper.subprocess, "Popen", return_value=process):
            engine = wrapper.StockfishEngine(path=str(SOURCE), depth=3, movetime_ms=0)
        self.assertEqual(engine.best_move("synthetic position"), "e2e4")
        process.stdin.write.assert_any_call("go depth 3\n")
        engine.quit()

    def test_move_stops_at_first_eof(self):
        engine = self.make_engine()
        # A guard line bounds the regression even if EOF is ignored.
        engine.proc.stdout.readline.side_effect = ["", "bestmove e2e4\n"]
        with self.assertRaisesRegex(RuntimeError, "EOF"):
            engine.best_move("synthetic position")
        self.assertEqual(engine.proc.stdout.readline.call_count, 1)

    def test_failed_handshake_reaps_child(self):
        process = Mock()
        process.stdout.readline.side_effect = ["", "uciok\n", "readyok\n"]
        with patch.object(wrapper.subprocess, "Popen", return_value=process):
            with self.assertRaisesRegex(RuntimeError, "EOF"):
                wrapper.StockfishEngine(path=str(SOURCE))
        process.stdin.write.assert_any_call("quit\n")
        process.wait.assert_called_once_with(timeout=3)
        process.kill.assert_not_called()


if __name__ == "__main__":
    unittest.main()

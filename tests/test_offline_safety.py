"""Regression checks that deliberately never open a device or run an engine."""
import contextlib
import importlib.util
import io
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch

SOURCE = Path(__file__).resolve().parents[1] / "chess_bot.py"


def forbidden(*args, **kwargs):
    raise AssertionError("Unexpected device, engine, or remote access")


class OfflineSafetyTests(unittest.TestCase):
    def setUp(self):
        # Deliberately fake dependencies at the boundary, not the code under test.
        fixtures = {
            "chess": types.SimpleNamespace(square_file=lambda n: n % 8,
                                            square_rank=lambda n: n // 8),
            "config": types.SimpleNamespace(),
            "adb_controller": types.SimpleNamespace(ADBController=forbidden),
            "board_analyzer": types.SimpleNamespace(BoardAnalyzer=forbidden,
                                                     load_board_state=forbidden),
            "stockfish_wrapper": types.SimpleNamespace(StockfishEngine=forbidden),
        }
        guard = patch.dict(sys.modules, fixtures)
        guard.start()
        self.addCleanup(guard.stop)
        for target in ("subprocess.Popen", "socket.socket", "socket.create_connection"):
            guard = patch(target, side_effect=AssertionError("unexpected external access"))
            guard.start()
            self.addCleanup(guard.stop)
        spec = importlib.util.spec_from_file_location("offline_chess_bot", SOURCE)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    def test_help_before_initialization(self):
        with patch.object(sys, "argv", ["chess_bot.py", "--help"]), contextlib.redirect_stdout(io.StringIO()) as out:
            with self.assertRaises(SystemExit) as exc:
                self.module.main()
        self.assertEqual(exc.exception.code, 0)
        help_text = out.getvalue()
        self.assertIn("--dry-run", help_text)
        for option in ("--color", "--white-at-bottom", "--black-at-bottom", "--no-swipe"):
            self.assertNotIn(option, help_text)

    def test_invalid_integer_before_initialization(self):
        with patch.object(sys, "argv", ["chess_bot.py", "--depth", "bad"]), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as exc:
                self.module.main()
        self.assertEqual(exc.exception.code, 2)

    def test_once_cleans_up_engine_on_failure(self):
        bot = Mock()
        failure = RuntimeError("synthetic capture failure")
        bot.run_once.side_effect = failure
        with patch.object(self.module, "ChessBot", return_value=bot), \
                patch.object(sys, "argv", ["chess_bot.py", "--once", "--dry-run"]):
            with self.assertRaises(RuntimeError) as caught:
                self.module.main()
        self.assertIs(caught.exception, failure)
        bot.run_once.assert_called_once_with()
        bot.engine.quit.assert_called_once_with()

    def test_dry_run_never_sends_touch_input(self):
        bot = self.module.ChessBot.__new__(self.module.ChessBot)
        bot.board_rect = (0, 0, 80, 80)
        bot.white_at_bottom = True
        bot.dry_run = True
        bot.adb = Mock()
        bot.adb.tap.side_effect = forbidden
        move = types.SimpleNamespace(from_square=8, to_square=16,
                                     promotion=None, uci=lambda: "fixture")
        with contextlib.redirect_stdout(io.StringIO()):
            bot.perform_move(move)
        bot.adb.assert_not_called()
        bot.adb.tap.assert_not_called()

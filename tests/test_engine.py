import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import chess
import chess.engine
from autochess.ai import engine


class EngineTests(unittest.TestCase):
    def configurableEngine(self):
        process = Mock()
        process.options = {
            "Skill Level": chess.engine.Option("Skill Level", "spin", 20, 0, 20, []),
            "UCI_LimitStrength": chess.engine.Option("UCI_LimitStrength", "check", False, None, None, [])
        }
        return process

    def testAllDifficultyPresetsUseSkillLevel(self):
        for name, level in [("beginner", 0), ("casual", 5), ("intermediate", 10), ("advanced", 15), ("maximum", 20)]:
            with self.subTest(difficulty=name):
                process = self.configurableEngine()
                self.assertEqual(engine.configureDifficulty(process, name), level)
                process.configure.assert_called_once_with({"UCI_LimitStrength": False, "Skill Level": level})

    def testInvalidDifficulty(self):
        process = self.configurableEngine()
        with self.assertRaises(ValueError):
            engine.configureDifficulty(process, "unknown")
        process.configure.assert_not_called()

    def testMissingStrengthOptions(self):
        process = self.configurableEngine()
        del process.options["UCI_LimitStrength"]
        with self.assertRaises(RuntimeError):
            engine.configureDifficulty(process, "beginner")
        process.configure.assert_not_called()

    def testUnsupportedSkillRange(self):
        process = self.configurableEngine()
        process.options["Skill Level"] = chess.engine.Option("Skill Level", "spin", 10, 0, 10, [])
        with self.assertRaises(RuntimeError):
            engine.configureDifficulty(process, "maximum")
        process.configure.assert_not_called()

    def testStartEngineUsesProvidedPath(self):
        path = Path(__file__).resolve()
        with patch("chess.engine.SimpleEngine.popen_uci") as start:
            self.assertIs(engine.startEngine(path), start.return_value)
            start.assert_called_once_with(str(path))

    def testMissingEnginePath(self):
        path = Path(__file__).resolve().with_name("missing-stockfish-test.exe")
        with patch("chess.engine.SimpleEngine.popen_uci") as start:
            with self.assertRaises(FileNotFoundError):
                engine.startEngine(path)
            start.assert_not_called()

    def testMoveRecommendationDoesNotCommit(self):
        gameBoard = chess.Board()
        before = gameBoard.fen()
        process = Mock()
        process.play.return_value.move = chess.Move.from_uci("e2e4")

        move = engine.getEngineMove(process, gameBoard, thinkTime=0.2)

        self.assertEqual(move.uci(), "e2e4")
        self.assertEqual(gameBoard.fen(), before)
        self.assertEqual(gameBoard.move_stack, [])
        process.play.assert_called_once_with(gameBoard, chess.engine.Limit(time=0.2))

    def testFinishedGameDoesNotRequestMove(self):
        gameBoard = chess.Board("4k3/8/8/8/8/8/8/4K3 w - - 0 1")
        process = Mock()
        self.assertIsNone(engine.getEngineMove(process, gameBoard))
        process.play.assert_not_called()

    def testInvalidThinkTimes(self):
        process = Mock()
        for time in [0, -1, float("inf"), float("nan"), "fast"]:
            with self.subTest(time=time):
                with self.assertRaises(ValueError):
                    engine.getEngineMove(process, chess.Board(), time)
        process.play.assert_not_called()

    def testInvalidEngineRecommendation(self):
        gameBoard = chess.Board()
        process = Mock()
        for move in [None, chess.Move.from_uci("e2e5")]:
            with self.subTest(move=move):
                process.play.return_value.move = move
                with self.assertRaises(RuntimeError):
                    engine.getEngineMove(process, gameBoard)
                self.assertEqual(gameBoard.fen(), chess.STARTING_FEN)

    def testStopEngine(self):
        process = Mock()
        engine.stopEngine(process)
        process.quit.assert_called_once_with()

    def testStopAlreadyTerminatedEngine(self):
        process = Mock()
        process.quit.side_effect = chess.engine.EngineTerminatedError("Engine exited")
        engine.stopEngine(process)
        process.close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()

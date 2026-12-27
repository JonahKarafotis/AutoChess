import contextlib
import io
import unittest
from unittest.mock import Mock, patch

import chess
from autochess.ui import cli as main
from autochess.core import reconciliation


class AIGameTests(unittest.TestCase):
    def makeEngine(self, moves):
        process = Mock()
        process.id = {"name": "Test Stockfish"}
        process.options = {
            "Skill Level": chess.engine.Option("Skill Level", "spin", 20, 0, 20, []),
            "UCI_LimitStrength": chess.engine.Option("UCI_LimitStrength", "check", False, None, None, [])
        }
        process.play.side_effect = [Mock(move=chess.Move.from_uci(move)) for move in moves]
        return process

    def runInteractive(self, process, inputs, humanColor=chess.WHITE, gameBoard=None):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch("builtins.input", side_effect=inputs) as prompt:
            physicalBoard, result = main.runGame(gameBoard, stockfish=process, humanColor=humanColor)
            self.assertEqual(prompt.call_count, len(inputs))
        self.assertEqual(reconciliation.compareBoards(physicalBoard, result), [])
        return result, output.getvalue()

    def testHumanWhiteAndComputerBlack(self):
        process = self.makeEngine(["e7e5"])
        result, output = self.runInteractive(process, ["e2", "e4", "y", "", "quit"])
        self.assertEqual([move.uci() for move in result.move_stack], ["e2e4", "e7e5"])
        self.assertIn("Stockfish selected: e5 (e7e5)", output)
        self.assertIn("Stockfish move committed: e7e5", output)
        self.assertEqual(process.play.call_count, 1)

    def testHumanBlackAndComputerWhite(self):
        process = self.makeEngine(["e2e4", "g1f3"])
        result, output = self.runInteractive(
            process, ["", "e7", "e5", "y", "", "quit"], humanColor=chess.BLACK
        )
        self.assertEqual([move.uci() for move in result.move_stack], ["e2e4", "e7e5", "g1f3"])
        self.assertEqual(process.play.call_count, 2)
        self.assertIn("Stockfish move committed: g1f3", output)

    def testManualComputerMoveMatchesSelectedMove(self):
        process = self.makeEngine(["e7e5"])
        result, output = self.runInteractive(process, ["e2", "e4", "y", "e7e5", "quit"])
        self.assertEqual([move.uci() for move in result.move_stack], ["e2e4", "e7e5"])
        self.assertIn("Stockfish move committed: e7e5", output)

    def testWrongLegalReplyRequiresRecoveryAndKeepsPendingMove(self):
        process = self.makeEngine(["e7e5"])
        result, output = self.runInteractive(process, ["e2", "e4", "y", "d7d5", "1", "", "quit"])
        self.assertEqual([move.uci() for move in result.move_stack], ["e2e4", "e7e5"])
        self.assertIn("Physical placement does not match Stockfish's selected move", output)
        self.assertIn("Board synchronized. Resuming game.", output)
        self.assertEqual(output.count("Stockfish selected: e5 (e7e5)"), 2)
        self.assertEqual(process.play.call_count, 1)

    def testInvalidInputDoesNotRequestAnotherMove(self):
        process = self.makeEngine(["e7e5"])
        result, output = self.runInteractive(process, ["e2", "e4", "y", "bad", "z9e5", "", "quit"])
        self.assertEqual([move.uci() for move in result.move_stack], ["e2e4", "e7e5"])
        self.assertIn("Invalid move.", output)
        self.assertIn("Invalid starting square", output)
        self.assertEqual(process.play.call_count, 1)

    def testQuitBeforeExecutingComputerMove(self):
        process = self.makeEngine(["e7e5"])
        result, output = self.runInteractive(process, ["e2", "e4", "y", "quit"])
        self.assertEqual([move.uci() for move in result.move_stack], ["e2e4"])
        self.assertNotIn("Stockfish move committed:", output)

    def testComputerPromotionAndGameCompletion(self):
        gameBoard = chess.Board("4k3/P7/8/8/8/8/8/4K3 w - - 0 1")
        process = self.makeEngine(["a7a8n"])
        result, output = self.runInteractive(process, [""], humanColor=chess.BLACK, gameBoard=gameBoard)
        self.assertEqual([move.uci() for move in result.move_stack], ["a7a8n"])
        self.assertIn("Promotion: replaced the pawn with N", output)
        self.assertIn("Game over: Insufficient material", output)

    def testComputerCheckmateStopsGame(self):
        gameBoard = chess.Board()
        for move in ["f2f3", "e7e5", "g2g4"]:
            gameBoard.push_uci(move)
        process = self.makeEngine(["d8h4"])
        result, output = self.runInteractive(process, [""], gameBoard=gameBoard)
        self.assertTrue(result.is_checkmate())
        self.assertIn("Black wins!", output)
        self.assertEqual(process.play.call_count, 1)

    def testEngineFailurePreservesCommittedPosition(self):
        process = self.makeEngine([])
        process.play.side_effect = chess.engine.EngineTerminatedError("Test engine stopped")
        result, output = self.runInteractive(process, ["e2", "e4", "y"])
        self.assertEqual([move.uci() for move in result.move_stack], ["e2e4"])
        self.assertIn("Stockfish error", output)
        self.assertIn("Logical board unchanged", output)

    def testMenuStartsAndStopsOneEngine(self):
        process = self.makeEngine(["e7e5"])
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch("builtins.input", side_effect=["1", "2", "white", "e2", "e4", "y", "", "quit"]), patch("autochess.ai.engine.startEngine", return_value=process) as start, patch("autochess.ai.engine.stopEngine") as stop:
            main.main(saveDirectory=None)
        start.assert_called_once_with()
        stop.assert_called_once_with(process)
        process.configure.assert_called_once_with({"UCI_LimitStrength": False, "Skill Level": 5})
        self.assertIn("Difficulty: Casual", output.getvalue())

    def testTwoPlayerModeDoesNotStartStockfish(self):
        with contextlib.redirect_stdout(io.StringIO()), patch("builtins.input", side_effect=["2", "quit"]), patch("autochess.ai.engine.startEngine") as start:
            main.main(saveDirectory=None)
        start.assert_not_called()

    def testMenuHandlesStartupFailure(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch("builtins.input", side_effect=["1", "", "", "2", "quit"]), patch("autochess.ai.engine.startEngine", side_effect=FileNotFoundError("Missing engine")), patch("autochess.ai.engine.stopEngine") as stop:
            main.main(saveDirectory=None)
        self.assertIn("Unable to start Stockfish", output.getvalue())
        stop.assert_not_called()

    def testMenuStopsEngineOnGameFailure(self):
        process = self.makeEngine([])
        with contextlib.redirect_stdout(io.StringIO()), patch("builtins.input", side_effect=["1", "", ""]), patch("autochess.ai.engine.startEngine", return_value=process), patch("autochess.ui.cli.runGame", side_effect=RuntimeError("Unexpected failure")), patch("autochess.ai.engine.stopEngine") as stop:
            with self.assertRaises(RuntimeError):
                main.main(saveDirectory=None)
        stop.assert_called_once_with(process)

    def testDifficultyMenuInputAndDefault(self):
        for inputs, expected in [([""], "casual"), (["5"], "maximum"), (["invalid", "Beginner"], "beginner")]:
            with self.subTest(inputs=inputs), contextlib.redirect_stdout(io.StringIO()), patch("builtins.input", side_effect=inputs):
                self.assertEqual(main.selectDifficulty(), expected)

    def testConfigurationFailureStopsEngineAndReturnsToMenu(self):
        process = self.makeEngine([])
        process.configure.side_effect = chess.engine.EngineError("Configuration failed")
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch("builtins.input", side_effect=["1", "3", "white", "5"]), patch("autochess.ai.engine.startEngine", return_value=process), patch("autochess.ai.engine.stopEngine") as stop, patch("autochess.ui.cli.runGame") as run:
            main.main(saveDirectory=None)
        self.assertIn("Unable to configure Stockfish difficulty", output.getvalue())
        stop.assert_called_once_with(process)
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import chess.pgn
from autochess.storage import game_history
from autochess.ui import cli as main


class GameHistoryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.gamesPath = Path(self.directory.name) / "games"

    def makeBoard(self, moves, fen=None):
        gameBoard = chess.Board(fen) if fen is not None else chess.Board()
        for move in moves:
            gameBoard.push_uci(move)
        return gameBoard

    def readGame(self, filePath):
        with filePath.open(encoding="utf-8") as file:
            savedGame = chess.pgn.read_game(file)
            self.assertIsNotNone(savedGame)
            self.assertFalse(savedGame.errors)
            self.assertIsNone(chess.pgn.read_game(file))
        return savedGame

    def readOnlyGame(self):
        files = list(self.gamesPath.glob("*.pgn"))
        self.assertEqual(len(files), 1)
        return self.readGame(files[0])

    def assertSameGame(self, savedGame, gameBoard):
        self.assertEqual(savedGame.board().fen(), gameBoard.root().fen())
        self.assertEqual(list(savedGame.mainline_moves()), gameBoard.move_stack)
        self.assertEqual(savedGame.end().board().fen(), gameBoard.fen())

    def runInteractive(self, inputs, **kwargs):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch("builtins.input", side_effect=inputs) as prompt:
            _, gameBoard = main.runGame(saveDirectory=self.gamesPath, **kwargs)
            self.assertEqual(prompt.call_count, len(inputs))
        return gameBoard, output.getvalue()

    def testMoveHistoryAndExportDoNotChangeBoard(self):
        gameBoard = self.makeBoard(["d2d4", "g8f6", "c2c4", "e7e6"])
        before = gameBoard.copy()
        self.assertEqual(game_history.formatMoveHistory(gameBoard), "1. d4 Nf6 2. c4 e6")
        self.assertEqual(game_history.formatMoveHistory(chess.Board()), "")
        filePath = game_history.saveGame(gameBoard, directory=self.gamesPath)
        savedGame = self.readGame(filePath)
        self.assertSameGame(savedGame, before)
        self.assertEqual(gameBoard.fen(), before.fen())
        self.assertEqual(gameBoard.move_stack, before.move_stack)
        self.assertEqual(savedGame.headers["Result"], "*")
        self.assertEqual(savedGame.headers["Termination"], "unterminated")
        self.assertEqual(savedGame.headers["AutoChessReason"], "UNFINISHED")
        self.assertEqual(savedGame.headers["Event"], "AutoChess")

    def testNonstandardStartAndPromotion(self):
        gameBoard = self.makeBoard(["a2a1q"], "4k3/8/8/8/8/8/p7/4K3 b - - 0 17")
        self.assertEqual(game_history.formatMoveHistory(gameBoard), "17... a1=Q+")
        savedGame = self.readGame(game_history.saveGame(gameBoard, directory=self.gamesPath))
        self.assertSameGame(savedGame, gameBoard)
        self.assertEqual(savedGame.headers["SetUp"], "1")

    def testRepeatedExportsUseDistinctFiles(self):
        gameBoard = self.makeBoard(["e2e4"])
        first = game_history.saveGame(gameBoard, directory=self.gamesPath)
        second = game_history.saveGame(gameBoard, directory=self.gamesPath)
        self.assertNotEqual(first, second)
        self.assertSameGame(self.readGame(first), gameBoard)
        self.assertSameGame(self.readGame(second), gameBoard)

    def testInteractiveHistoryAndUnfinishedExport(self):
        gameBoard, output = self.runInteractive(["d2", "d4", "y", "history", "d7", "d5", "y", "quit"])
        self.assertIn("Move history: 1. d4\n", output)
        self.assertIn("Move history: 1. d4 d5", output)
        self.assertIn("Game saved:", output)
        savedGame = self.readOnlyGame()
        self.assertEqual(savedGame.headers["Result"], "*")
        self.assertSameGame(savedGame, gameBoard)

    def testQuitDuringRecoveryExcludesUnconfirmedMove(self):
        gameBoard, output = self.runInteractive(["e2", "e4", "y", "e7", "e5", "n", "3"])
        self.assertIn("Move not committed", output)
        self.assertEqual([move.uci() for move in gameBoard.move_stack], ["e2e4"])
        self.assertSameGame(self.readOnlyGame(), gameBoard)

    def testCheckmateIsSavedAsCompletedGame(self):
        gameBoard, _ = self.runInteractive(["f2", "f3", "y", "e7", "e5", "y", "g2", "g4", "y", "d8", "h4", "y"])
        savedGame = self.readOnlyGame()
        self.assertEqual(savedGame.headers["Result"], "0-1")
        self.assertEqual(savedGame.headers["AutoChessReason"], "CHECKMATE")
        self.assertEqual(savedGame.headers["Termination"], "normal")
        self.assertSameGame(savedGame, gameBoard)

    def testClaimedDrawIsSavedDespiteActiveLogicalBoard(self):
        gameBoard = self.makeBoard(["g1f3", "g8f6", "f3g1", "f6g8"] * 2)
        self.assertIsNone(gameBoard.outcome())
        self.runInteractive(["claim draw"], gameBoard=gameBoard)
        savedGame = self.readOnlyGame()
        self.assertEqual(savedGame.headers["Result"], "1/2-1/2")
        self.assertEqual(savedGame.headers["AutoChessReason"], "THREEFOLD_REPETITION")
        self.assertSameGame(savedGame, gameBoard)

    def testAutomaticDrawFromCustomPosition(self):
        gameBoard = self.makeBoard([], "4k3/8/8/8/8/8/8/4K3 w - - 0 1")
        self.runInteractive([], gameBoard=gameBoard)
        savedGame = self.readOnlyGame()
        self.assertEqual(savedGame.headers["Result"], "1/2-1/2")
        self.assertEqual(savedGame.headers["AutoChessReason"], "INSUFFICIENT_MATERIAL")
        self.assertSameGame(savedGame, gameBoard)

    def testStockfishMenuSavesColorDifficultyAndCommittedMoves(self):
        process = Mock()
        process.id = {"name": "Test Stockfish"}
        process.play.side_effect = [Mock(move=chess.Move.from_uci(move)) for move in ["d2d4", "c2c4"]]
        inputs = ["1", "1", "black", "history", "", "d7", "d5", "y", "quit"]
        with contextlib.redirect_stdout(io.StringIO()), patch("builtins.input", side_effect=inputs), patch("autochess.ai.engine.startEngine", return_value=process), patch("autochess.ai.engine.configureDifficulty", return_value=0), patch("autochess.ai.engine.stopEngine"):
            main.main(saveDirectory=self.gamesPath)
        savedGame = self.readOnlyGame()
        self.assertEqual(savedGame.headers["White"], "Test Stockfish")
        self.assertEqual(savedGame.headers["Black"], "Human")
        self.assertEqual(savedGame.headers["AutoChessDifficulty"], "Beginner")
        self.assertEqual(savedGame.headers["Result"], "*")
        self.assertSameGame(savedGame, self.makeBoard(["d2d4", "d7d5"]))
        self.assertEqual(process.play.call_count, 2)

    def testEmptyQuitDoesNotCreateFile(self):
        _, output = self.runInteractive(["quit"])
        self.assertFalse(self.gamesPath.exists())
        self.assertNotIn("Game saved:", output)

    def testSaveFailureReportedWithoutLosingLogicalMoves(self):
        with patch("autochess.storage.game_history.saveGame", side_effect=OSError("Disk unavailable")):
            gameBoard, output = self.runInteractive(["e2", "e4", "y", "quit"])
        self.assertIn("Unable to save game: Disk unavailable", output)
        self.assertNotIn("Game saved:", output)
        self.assertEqual(len(gameBoard.move_stack), 1)


if __name__ == "__main__":
    unittest.main()

import gc
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

import chess
import chess.pgn
from autochess.ui import desktop as gui
from autochess.training import openings
from autochess.training import puzzles


class GuiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        self.root.withdraw()
        self.app = gui.AutoChessApp(
            self.root, saveDirectory=self.directory / "games",
            puzzlePath=puzzles.STARTER_PATH, openingPath=openings.STARTER_PATH,
            puzzleProgressPath=self.directory / "puzzles.json",
            openingProgressPath=self.directory / "openings.json"
        )
        self.addCleanup(self.closeApp)
        self.root.update()

    def closeApp(self):
        self.waitFor(lambda: not self.app.busy)
        self.app.close()
        self.app.executor.shutdown(wait=True)
        self.app = None
        self.root = None
        gc.collect()

    def waitFor(self, predicate, timeout=10):
        limit = time.monotonic() + timeout
        while time.monotonic() < limit:
            self.root.update()
            if predicate():
                return
            time.sleep(0.02)
        self.fail("GUI did not reach expected state")

    def clickMove(self, uci):
        move = chess.Move.from_uci(uci)
        self.app.onSquare(move.from_square)
        self.app.onSquare(move.to_square)
        self.assertTrue(self.app.session.synchronized)

    def testPlayFlipHistoryAndSave(self):
        self.app.gameType.set("Two-player")
        self.app.startGame()
        self.assertEqual(self.app.boardView.displaySquare(0, 0), chess.A8)
        self.app.flipBoard()
        self.assertEqual(self.app.boardView.displaySquare(0, 0), chess.H1)
        self.clickMove("e2e4")
        self.clickMove("e7e5")
        self.assertIn("1. e4 e5", self.app.historyText.get("1.0", "end"))
        with patch("autochess.ui.desktop.messagebox.askyesno", return_value=True):
            self.app.endSession()
        files = list((self.directory / "games").glob("*.pgn"))
        self.assertEqual(len(files), 1)
        with files[0].open(encoding="utf-8") as handle:
            saved = chess.pgn.read_game(handle)
        self.assertEqual(list(saved.mainline_moves()), self.app.session.logicalBoard.move_stack)

    def testPuzzleHintAndProgress(self):
        self.app.switchView("puzzles")
        self.waitFor(lambda: not self.app.busy)
        puzzle = next(p for p in self.app.puzzleCollection if p.puzzleId == "local-fools-mate")
        with patch("autochess.ui.desktop.puzzles.selectPuzzle", return_value=puzzle):
            self.app.startPuzzle()
        self.app.hint()
        self.clickMove("d8h4")
        self.assertTrue(self.app.session.completed)
        record = puzzles.loadProgress(self.directory / "puzzles.json")[puzzle.puzzleId]
        self.assertEqual(record["solved"], 1)
        self.assertEqual(record["hints"], 1)

    def testOpeningSearchAndAutomatedReplies(self):
        self.app.switchView("openings")
        self.waitFor(lambda: not self.app.busy)
        self.app.searchVar.set("Italian Game")
        self.root.update()
        self.app.openingTree.selection_set("0")
        self.app.selectOpening()
        self.assertEqual(self.app.selectedOpening.name, "Italian Game")
        self.app.trainingMode.set("Recall")
        self.app.startOpening()
        for uci in ("e2e4", "g1f3", "f1c4"):
            self.clickMove(uci)
            self.waitFor(lambda: self.app.session.playerTurn or self.app.session.completed)
        self.assertTrue(self.app.session.completed)
        records = openings.loadProgress(self.directory / "openings.json")
        self.assertEqual(next(iter(records.values()))["recallCompleted"], 1)


if __name__ == "__main__":
    unittest.main()

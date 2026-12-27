import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import chess
from autochess.ui import cli as main
from autochess.training import openings
from autochess.core import reconciliation


class OpeningTests(unittest.TestCase):
    def setUp(self):
        self.collection = openings.loadOpenings(openings.STARTER_PATH)
        self.byName = {opening.name: opening for opening in self.collection}
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.progressPath = Path(self.temp.name) / "opening_progress.json"

    def runInteractive(self, opening, inputs, side="white", mode="guided"):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch("builtins.input", side_effect=inputs) as prompt:
            result, physicalBoard, gameBoard = openings.runOpening(opening, side, mode)
            self.assertEqual(prompt.call_count, len(inputs))
        self.assertEqual(reconciliation.compareBoards(physicalBoard, gameBoard), [])
        return result, gameBoard, output.getvalue()

    def lineInputs(self, opening, side):
        result = []
        for index, move in enumerate(opening.moves):
            if side == "both" or (side == "white" and index % 2 == 0) or (side == "black" and index % 2 == 1):
                uci = move.uci()
                result.extend([uci[:2], uci[2:4]])
                if move.promotion:
                    result.append(uci[4])
        return result

    def testEveryStarterLineCanBePracticed(self):
        self.assertGreaterEqual(len(self.collection), 40)
        for opening in self.collection:
            with self.subTest(opening=opening.name):
                result, gameBoard, output = self.runInteractive(opening, self.lineInputs(opening, "both"), "both")
                self.assertTrue(result["completed"])
                self.assertEqual(gameBoard.move_stack, list(opening.moves))
                self.assertEqual(result["wrongMoves"], 0)
                self.assertIn("Opening line completed!", output)

    def testSearchCaseInsensitivePartialNameAndEco(self):
        results = openings.searchOpenings(self.collection, "SICILIAN najdorf")
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].name, "Sicilian Defense: Najdorf Variation")
        self.assertEqual(openings.searchOpenings(self.collection, "B90"), results)
        self.assertEqual(openings.searchOpenings(self.collection, "Sicilian Defense")[0].name, "Sicilian Defense")
        self.assertEqual(len(openings.searchOpenings(self.collection, "")), len(self.collection))
        self.assertEqual(openings.searchOpenings(self.collection, "not an opening"), [])

    def testSearchIgnoresAccentsApostrophesAndBritishSpelling(self):
        self.assertEqual(openings.searchOpenings(self.collection, "grunfeld defence")[0].name, "Grünfeld Defense")
        self.assertEqual(openings.searchOpenings(self.collection, "queens gambit")[0].name, "Queen's Gambit")
        self.assertEqual(openings.searchOpenings(self.collection, "reti")[0].name, "Réti Opening")

    def testSearchPaginationAndPreview(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch("builtins.input", side_effect=["", "next", "view 13", "previous", "next", "13"]):
            selected = openings.selectOpening(self.collection)
        self.assertEqual(selected, openings.searchOpenings(self.collection, "")[12])
        self.assertIn("Page 2/", output.getvalue())
        self.assertIn(selected.pgn, output.getvalue())

    def testSearchCanRetryAfterNoResultsAndQuit(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch("builtins.input", side_effect=["impossible", "london", "search", "B90", "quit"]):
            self.assertIsNone(openings.selectOpening(self.collection))
        self.assertIn("No matching openings", output.getvalue())
        self.assertIn("London System", output.getvalue())
        self.assertIn("Najdorf", output.getvalue())

    def testDifferentMoveOrdersWithSameNameRemainDistinct(self):
        first = openings.parseOpening({"eco": "A10", "name": "Test Opening", "pgn": "1. c4 e5 2. Nf3 Nf6"})
        second = openings.parseOpening({"eco": "A10", "name": "Test Opening", "pgn": "1. Nf3 Nf6 2. c4 e5"})
        self.assertNotEqual(first.openingId, second.openingId)
        self.assertEqual(len(openings.searchOpenings([first, second], "test opening")), 2)

    def testMalformedOpeningRejectedInsteadOfAcceptingPartialLine(self):
        for pgn in ["1. e4 nonsense", "1. e5", "1. --", "", "1."]:
            with self.subTest(pgn=pgn), self.assertRaises(ValueError):
                openings.parseOpening({"eco": "C20", "name": "Test", "pgn": pgn})
        with self.assertRaises(ValueError):
            openings.parseOpening({"eco": "X99", "name": "Test", "pgn": "1. e4"})

    def testWhitePracticeExecutesRecordedBlackReplies(self):
        opening = self.byName["Italian Game"]
        result, gameBoard, output = self.runInteractive(opening, self.lineInputs(opening, "white"), "white")
        self.assertTrue(result["completed"])
        self.assertEqual(gameBoard.move_stack, list(opening.moves))
        self.assertIn("Opponent reply: e5 (e7e5)", output)
        self.assertIn("Opponent reply: Nc6 (b8c6)", output)
        self.assertIn("Play Bc4 (f1c4)", output)

    def testBlackPracticeExecutesWhiteMovesIncludingFinalOne(self):
        opening = self.byName["Italian Game"]
        result, gameBoard, output = self.runInteractive(opening, self.lineInputs(opening, "black"), "black", "recall")
        self.assertTrue(result["completed"])
        self.assertEqual(gameBoard.move_stack, list(opening.moves))
        self.assertIn("Opponent reply: e4 (e2e4)", output)
        self.assertIn("Opponent reply: Bc4 (f1c4)", output)
        self.assertNotIn("Play e5", output)

    def testShortLineWithoutBlackMoveCannotBePracticedAsBlack(self):
        opening = self.byName["English Opening"]
        self.assertFalse(openings.supportsSide(opening, "black"))
        with self.assertRaises(ValueError):
            openings.runOpening(opening, "black")
        with contextlib.redirect_stdout(io.StringIO()), patch("builtins.input", side_effect=["black", "white"]):
            self.assertEqual(openings.chooseSide(opening), "white")

    def testLegalDeviationIsNotTreatedAsIllegalAndRestored(self):
        opening = self.byName["Italian Game"]
        inputs = ["d2", "d4", *self.lineInputs(opening, "white")]
        result, gameBoard, output = self.runInteractive(opening, inputs, "white", "recall")
        self.assertTrue(result["completed"])
        self.assertEqual(result["wrongMoves"], 1)
        self.assertEqual(gameBoard.move_stack, list(opening.moves))
        self.assertIn("d4 is legal, but is outside this selected opening line", output)

    def testIllegalPhysicalMovementLeavesLogicalHistoryUnchanged(self):
        opening = self.byName["Italian Game"]
        result, gameBoard, output = self.runInteractive(opening, ["e2", "e5", "quit"], mode="recall")
        self.assertFalse(result["completed"])
        self.assertEqual(result["wrongMoves"], 1)
        self.assertEqual(gameBoard.move_stack, [])
        self.assertIn("No matching legal move detected", output)

    def testRecallHintsAndLineRevealCounted(self):
        opening = self.byName["Italian Game"]
        result, gameBoard, output = self.runInteractive(opening, ["hint", "hint", "line", "quit"], mode="recall")
        self.assertEqual(result["hints"], 3)
        self.assertEqual(gameBoard.move_stack, [])
        self.assertIn("Hint: move the piece on e2", output)
        self.assertIn("Hint: e4 (e2e4)", output)
        self.assertIn("Opening line: " + opening.pgn, output)
        self.assertNotIn("Play e4", output)

    def testGuidedExplanationDoesNotPretendToUseStockfish(self):
        opening = self.byName["Italian Game"]
        result, _, output = self.runInteractive(opening, self.lineInputs(opening, "white"), "white", "guided")
        self.assertTrue(result["completed"])
        self.assertIn("This move is part of the selected opening line", output)
        self.assertNotIn("Stockfish prefers", output)

    def testProgressRoundTripDistinguishesSideAndMode(self):
        opening = self.byName["Italian Game"]
        result = {"completed": True, "wrongMoves": 1, "hints": 2}
        progress = {}
        openings.recordAttempt(progress, opening, "white", "guided", result)
        openings.recordAttempt(progress, opening, "white", "recall", result)
        openings.recordAttempt(progress, opening, "black", "recall", {"completed": False, "wrongMoves": 0, "hints": 1})
        openings.saveProgress(progress, self.progressPath)
        loaded = openings.loadProgress(self.progressPath)
        white = loaded[openings.progressKey(opening, "white")]
        black = loaded[openings.progressKey(opening, "black")]
        self.assertEqual((white["attempts"], white["guidedCompleted"], white["recallCompleted"], white["hints"]), (2, 1, 1, 4))
        self.assertEqual((black["attempts"], black["recallCompleted"], black["hints"]), (1, 0, 1))

    def testCorruptProgressIsNotOverwritten(self):
        self.progressPath.write_text("bad json")
        with contextlib.redirect_stdout(io.StringIO()), patch("builtins.input") as prompt:
            openings.runTrainer(openings.STARTER_PATH, self.progressPath)
        prompt.assert_not_called()
        self.assertEqual(self.progressPath.read_text(), "bad json")

    def testTrainerSearchPracticeAndProgressWithoutEngine(self):
        opening = self.byName["Italian Game"]
        inputs = ["italian game", "1", "white", "recall", *self.lineInputs(opening, "white"), "quit"]
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch("builtins.input", side_effect=inputs), patch("autochess.ai.engine.startEngine") as start:
            openings.runTrainer(openings.STARTER_PATH, self.progressPath)
        start.assert_not_called()
        progress = openings.loadProgress(self.progressPath)
        self.assertEqual(progress[openings.progressKey(opening, "white")]["recallCompleted"], 1)
        self.assertIn("1 practiced", output.getvalue())

    def testMainMenuOpensOpeningTrainer(self):
        with contextlib.redirect_stdout(io.StringIO()), patch("builtins.input", side_effect=["4", "5"]), \
                patch("autochess.training.openings.runTrainer") as train, patch("autochess.ai.engine.startEngine") as start:
            main.main(saveDirectory=None)
        train.assert_called_once_with()
        start.assert_not_called()


if __name__ == "__main__":
    unittest.main()

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import chess
from autochess.ui import cli as main
from autochess.training import puzzles
from autochess.core import reconciliation


class PuzzleTests(unittest.TestCase):
    def setUp(self):
        self.collection = puzzles.loadPuzzles(puzzles.STARTER_PATH)
        self.byId = {puzzle.puzzleId: puzzle for puzzle in self.collection}
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.progressPath = Path(self.temp.name) / "progress.json"

    def runInteractive(self, puzzle, inputs):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch("builtins.input", side_effect=inputs) as prompt:
            result, physicalBoard, gameBoard = puzzles.runPuzzle(puzzle)
            self.assertEqual(prompt.call_count, len(inputs))
        self.assertEqual(reconciliation.compareBoards(physicalBoard, gameBoard), [])
        return result, gameBoard, output.getvalue()

    def solutionInputs(self, puzzle):
        inputs = []
        for move in puzzle.moves[1::2]:
            uci = move.uci()
            inputs.extend([uci[:2], uci[2:4]])
            if len(uci) == 5:
                inputs.append(uci[4])
        return inputs

    def testEveryStarterPositionIsValidAndPlayable(self):
        self.assertGreaterEqual(len(self.collection), 10)
        self.assertEqual(len(self.collection), len(self.byId))
        self.assertEqual(set(puzzle.difficulty for puzzle in self.collection), set(puzzles.DIFFICULTIES))
        for puzzle in self.collection:
            with self.subTest(puzzle=puzzle.puzzleId):
                result, gameBoard, output = self.runInteractive(puzzle, self.solutionInputs(puzzle))
                self.assertTrue(result["solved"])
                self.assertEqual(result["wrongMoves"], 0)
                self.assertEqual(gameBoard.move_stack, list(puzzle.moves))
                self.assertIn("Puzzle solved!", output)
                if "mate" in puzzle.themes:
                    self.assertTrue(gameBoard.is_checkmate())

    def testLichessSetupMoveIsAppliedBeforePlayersTurn(self):
        puzzle = self.byId["00sHx"]
        gameBoard = puzzle.startingBoard()
        self.assertEqual(gameBoard.turn, chess.WHITE)
        self.assertEqual(gameBoard.piece_at(chess.D7), chess.Piece(chess.KING, chess.BLACK))
        self.assertEqual(gameBoard.peek(), puzzle.moves[0])
        self.assertIn(puzzle.moves[1], gameBoard.legal_moves)

    def testIncorrectLegalMoveIsRestoredBeforeRetry(self):
        puzzle = self.byId["local-fools-mate"]
        result, gameBoard, output = self.runInteractive(puzzle, ["e5", "e4", "d8", "h4"])
        self.assertEqual(result["wrongMoves"], 1)
        self.assertTrue(result["solved"])
        self.assertEqual(gameBoard.move_stack, list(puzzle.moves))
        self.assertIn("Incorrect solution. Restoring the board", output)

    def testIllegalPhysicalMoveDoesNotCommit(self):
        puzzle = self.byId["local-fools-mate"]
        result, gameBoard, output = self.runInteractive(puzzle, ["d8", "d3", "quit"])
        self.assertEqual(result["wrongMoves"], 1)
        self.assertFalse(result["solved"])
        self.assertEqual(gameBoard.move_stack, [puzzle.moves[0]])
        self.assertIn("Incorrect solution", output)

    def testMalformedSquareDoesNotChangeBoard(self):
        puzzle = self.byId["local-fools-mate"]
        result, gameBoard, output = self.runInteractive(puzzle, ["bad", "d8", "z9", "quit"])
        self.assertEqual(result["wrongMoves"], 0)
        self.assertEqual(gameBoard.move_stack, [puzzle.moves[0]])
        self.assertIn("Invalid starting square", output)
        self.assertIn("Invalid destination square", output)

    def testHintsRevealOriginThenStoredSolution(self):
        puzzle = self.byId["local-fools-mate"]
        result, gameBoard, output = self.runInteractive(puzzle, ["hint", "hint", "d8", "h4"])
        self.assertEqual(result["hints"], 2)
        self.assertEqual(result["wrongMoves"], 0)
        self.assertTrue(result["solved"])
        self.assertEqual(gameBoard.move_stack, list(puzzle.moves))
        self.assertIn("Hint: move the piece on d8", output)
        self.assertIn("Hint: Qh4# (d8h4)", output)

    def testMultiMovePuzzleAutomaticallyCommitsKnownReply(self):
        puzzle = self.byId["local-queen-mate-two"]
        result, gameBoard, output = self.runInteractive(puzzle, ["e4", "f5", "hint", "g2", "g6"])
        self.assertTrue(result["solved"])
        self.assertEqual(result["hints"], 1)
        self.assertIn("Opponent reply: Kh6 (h5h6)", output)
        self.assertIn("Hint: move the piece on g2", output)
        self.assertTrue(gameBoard.is_checkmate())

    def testAlternativePromotionMateIsAccepted(self):
        puzzle = self.byId["local-promotion-mate"]
        result, gameBoard, output = self.runInteractive(puzzle, ["g7", "g8", "r"])
        self.assertTrue(result["solved"])
        self.assertEqual(gameBoard.peek().uci(), "g7g8r")
        self.assertTrue(gameBoard.is_checkmate())
        self.assertIn("Puzzle solved!", output)

    def testCancelledPromotionDoesNotChangeBoard(self):
        puzzle = self.byId["local-promotion-mate"]
        result, gameBoard, _ = self.runInteractive(puzzle, ["g7", "g8", "cancel", "skip"])
        self.assertFalse(result["solved"])
        self.assertEqual(result["action"], "skip")
        self.assertEqual(gameBoard.move_stack, [puzzle.moves[0]])

    def testDifficultyAndThemeFiltering(self):
        result = puzzles.filterPuzzles(self.collection, "beginner", "mateIn1")
        self.assertGreater(len(result), 1)
        self.assertTrue(all(p.difficulty == "beginner" and "mateIn1" in p.themes for p in result))
        self.assertEqual(puzzles.filterPuzzles(self.collection, "beginner", "not-a-theme"), [])
        self.assertEqual([puzzles.difficultyForRating(rating) for rating in [1199, 1200, 1599, 1600, 1999, 2000]],
                         ["beginner", "intermediate", "intermediate", "advanced", "advanced", "expert"])

    def testProgressRoundTripTracksAttemptsAndUniqueSolutions(self):
        self.assertEqual(puzzles.loadProgress(self.progressPath), {})
        progress = {}
        first = {"solved": False, "wrongMoves": 2, "hints": 1}
        second = {"solved": True, "wrongMoves": 1, "hints": 0}
        puzzles.recordAttempt(progress, "test-id", first)
        puzzles.saveProgress(progress, self.progressPath)
        progress = puzzles.loadProgress(self.progressPath)
        puzzles.recordAttempt(progress, "test-id", second)
        puzzles.saveProgress(progress, self.progressPath)
        self.assertEqual(puzzles.loadProgress(self.progressPath), {
            "test-id": {"attempts": 2, "solved": 1, "wrongMoves": 3, "hints": 1}})
        self.assertEqual(list(self.progressPath.parent.glob("*.tmp")), [])

    def testMalformedProgressIsNotOverwritten(self):
        self.progressPath.write_text("not json", encoding="utf-8")
        with self.assertRaises(ValueError):
            puzzles.loadProgress(self.progressPath)
        with contextlib.redirect_stdout(io.StringIO()), patch("builtins.input") as prompt:
            puzzles.runTrainer(puzzles.STARTER_PATH, self.progressPath)
        prompt.assert_not_called()
        self.assertEqual(self.progressPath.read_text(encoding="utf-8"), "not json")

    def testInvalidProgressCountsAreRejected(self):
        self.progressPath.write_text(json.dumps({"id": {"attempts": 1, "solved": 2, "wrongMoves": 0, "hints": 0}}))
        with self.assertRaises(ValueError):
            puzzles.loadProgress(self.progressPath)

    def testPreferUnsolvedThenAllowRepeats(self):
        first, second = self.collection[:2]
        progress = {first.puzzleId: {"solved": 1}}
        self.assertEqual(puzzles.selectPuzzle([first, second], progress), second)
        self.assertEqual(puzzles.selectPuzzle([first], progress), first)
        self.assertIsNone(puzzles.selectPuzzle([], progress))

    def testTrainerSavesSolvedAndSkippedPuzzlesAndDoesNotRepeat(self):
        first, second = self.collection[:2]
        with contextlib.redirect_stdout(io.StringIO()), patch("autochess.training.puzzles.loadPuzzles", return_value=[first, second]), \
                patch("autochess.training.puzzles.selectPuzzle", side_effect=lambda remaining, _: remaining[0]), \
                patch("builtins.input", side_effect=["1", "1", *self.solutionInputs(first), "", "skip"]), \
                patch("autochess.ai.engine.startEngine") as start:
            puzzles.runTrainer(progressPath=self.progressPath)
        start.assert_not_called()
        self.assertEqual(puzzles.loadProgress(self.progressPath), {
            first.puzzleId: {"attempts": 1, "solved": 1, "wrongMoves": 0, "hints": 0},
            second.puzzleId: {"attempts": 1, "solved": 0, "wrongMoves": 0, "hints": 0}})

    def testTrainerQuittingPersistsAttemptWithoutStartingAnother(self):
        with contextlib.redirect_stdout(io.StringIO()), patch("autochess.training.puzzles.loadPuzzles", return_value=self.collection[:1]), \
                patch("builtins.input", side_effect=["1", "1", "hint", "quit"]):
            puzzles.runTrainer(progressPath=self.progressPath)
        puzzle = self.collection[0]
        self.assertEqual(puzzles.loadProgress(self.progressPath)[puzzle.puzzleId],
                         {"attempts": 1, "solved": 0, "wrongMoves": 0, "hints": 1})

    def testMainMenuOpensTrainerAndReturnsToMainMenu(self):
        with contextlib.redirect_stdout(io.StringIO()), patch("builtins.input", side_effect=["3", "5"]), \
                patch("autochess.training.puzzles.runTrainer") as trainer, patch("autochess.ai.engine.startEngine") as start:
            main.main(saveDirectory=None)
        trainer.assert_called_once_with()
        start.assert_not_called()


if __name__ == "__main__":
    unittest.main()

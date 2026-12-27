import contextlib
import io
import unittest
from unittest.mock import patch

import chess
from autochess.core import game
from autochess.ui import cli as main
from autochess.core import reconciliation


class GameOutcomeTests(unittest.TestCase):
    def runInteractive(self, gameBoard, inputs):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch("builtins.input", side_effect=inputs) as prompt:
            physicalBoard, result = main.runGame(gameBoard)
            self.assertEqual(prompt.call_count, len(inputs))
        self.assertEqual(reconciliation.compareBoards(physicalBoard, result), [])
        return result, output.getvalue()

    def repeatedPosition(self, cycles):
        gameBoard = chess.Board()
        for _ in range(cycles):
            for move in ["g1f3", "g8f6", "f3g1", "f6g8"]:
                gameBoard.push_uci(move)
        return gameBoard

    def testActiveGame(self):
        gameBoard = chess.Board()
        self.assertIsNone(game.getGameOutcome(gameBoard))
        self.assertIsNone(game.getClaimableDraw(gameBoard))

    def testBothCheckmateWinners(self):
        whiteWins = chess.Board("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1")
        blackWins = chess.Board()
        for move in ["f2f3", "e7e5", "g2g4", "d8h4"]:
            blackWins.push_uci(move)

        self.assertEqual(game.getGameOutcome(whiteWins), {
            "winner": "White", "reason": "CHECKMATE", "result": "1-0"
        })
        self.assertEqual(game.getGameOutcome(blackWins), {
            "winner": "Black", "reason": "CHECKMATE", "result": "0-1"
        })

    def testAutomaticDraws(self):
        cases = [
            (chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"), "STALEMATE"),
            (chess.Board("4k3/8/8/8/8/8/8/4K3 w - - 0 1"), "INSUFFICIENT_MATERIAL"),
            (chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 150 76"), "SEVENTYFIVE_MOVES"),
            (self.repeatedPosition(4), "FIVEFOLD_REPETITION"),
        ]
        for gameBoard, reason in cases:
            with self.subTest(reason=reason):
                self.assertTrue(gameBoard.is_valid())
                before = gameBoard.fen()
                history = list(gameBoard.move_stack)
                self.assertEqual(game.getGameOutcome(gameBoard), {
                    "winner": None, "reason": reason, "result": "1/2-1/2"
                })
                self.assertIsNone(game.getClaimableDraw(gameBoard))
                self.assertEqual(gameBoard.fen(), before)
                self.assertEqual(gameBoard.move_stack, history)

    def testClaimableDrawsDoNotEndAutomatically(self):
        cases = [
            (self.repeatedPosition(2), "THREEFOLD_REPETITION"),
            (chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 100 51"), "FIFTY_MOVES"),
        ]
        for gameBoard, reason in cases:
            with self.subTest(reason=reason):
                before = gameBoard.fen()
                history = list(gameBoard.move_stack)
                self.assertIsNone(game.getGameOutcome(gameBoard))
                self.assertEqual(game.getClaimableDraw(gameBoard), {
                    "winner": None, "reason": reason, "result": "1/2-1/2"
                })
                self.assertEqual(gameBoard.fen(), before)
                self.assertEqual(gameBoard.move_stack, history)

    def testProspectiveDrawClaimNotYetSupported(self):
        # The library can claim based on a proposed next move; the prototype
        # only permits claims that are already established in the current state.
        fifty = chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 99 51")
        repetition = self.repeatedPosition(1)
        for move in ["g1f3", "g8f6", "f3g1"]:
            repetition.push_uci(move)
        self.assertTrue(fifty.can_claim_fifty_moves())
        self.assertTrue(repetition.can_claim_threefold_repetition())
        self.assertIsNone(game.getClaimableDraw(fifty))
        self.assertIsNone(game.getClaimableDraw(repetition))

    def testInteractiveCheckmateStopsPrompting(self):
        gameBoard, output = self.runInteractive(
            chess.Board(), ["f2", "f3", "y", "e7", "e5", "y", "g2", "g4", "y", "d8", "h4", "y"]
        )
        self.assertEqual(len(gameBoard.move_stack), 4)
        self.assertTrue(gameBoard.is_checkmate())
        self.assertIn("Game over: Checkmate", output)
        self.assertIn("Black wins!", output)
        self.assertIn("Result: 0-1", output)

    def testInteractiveAutomaticDrawsStopPrompting(self):
        cases = [
            (chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"), "Stalemate"),
            (chess.Board("4k3/8/8/8/8/8/8/4K3 w - - 0 1"), "Insufficient material"),
            (chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 150 76"), "75-move rule"),
            (self.repeatedPosition(4), "Fivefold repetition"),
        ]
        for gameBoard, reason in cases:
            with self.subTest(reason=reason):
                _, output = self.runInteractive(gameBoard, [])
                self.assertIn(f"Game over: {reason}", output)
                self.assertIn("Result: 1/2-1/2", output)

    def testAutomaticDrawAfterCommittedMove(self):
        gameBoard = chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 149 76")
        result, output = self.runInteractive(gameBoard, ["a1", "a2", "y"])
        self.assertIn("Game over: 75-move rule", output)
        self.assertEqual(result.halfmove_clock, 150)

    def testInteractiveDrawClaimPreservesHistory(self):
        for gameBoard, reason in [
            (self.repeatedPosition(2), "Threefold repetition"),
            (chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 100 51"), "50-move rule")
        ]:
            with self.subTest(reason=reason):
                before = gameBoard.fen()
                history = list(gameBoard.move_stack)
                result, output = self.runInteractive(gameBoard, ["claim draw"])
                self.assertIn(f"Game over: {reason} (claimed)", output)
                self.assertEqual(result.fen(), before)
                self.assertEqual(result.move_stack, history)

    def testInvalidClaimAndDecliningClaim(self):
        result, output = self.runInteractive(chess.Board(), ["claim draw", "e2", "e4", "y", "quit"])
        self.assertIn("No draw claim is available", output)
        self.assertNotIn("Game over:", output)
        self.assertEqual(len(result.move_stack), 1)

        result, output = self.runInteractive(
            chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 100 51"), ["a1", "a2", "y", "quit"]
        )
        self.assertIn("A draw claim is available", output)
        self.assertNotIn("Game over:", output)
        self.assertEqual(len(result.move_stack), 1)

    def testUnconfirmedCheckmateDoesNotEndGame(self):
        gameBoard = chess.Board()
        for move in ["f2f3", "e7e5", "g2g4"]:
            gameBoard.push_uci(move)
        before = gameBoard.fen()
        result, output = self.runInteractive(gameBoard, ["d8", "h4", "n", "1", "quit"])
        self.assertIn("Move not committed", output)
        self.assertNotIn("Game over:", output)
        self.assertEqual(result.fen(), before)

    def testDirectMoveHelperRejectsFinishedGame(self):
        gameBoard = chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 150 76")
        before = gameBoard.fen()
        self.assertFalse(game.playMove(gameBoard, "a1", "a2"))
        self.assertEqual(gameBoard.fen(), before)


if __name__ == "__main__":
    unittest.main()

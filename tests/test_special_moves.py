import contextlib
import io
import unittest
from copy import deepcopy
from unittest.mock import patch

import chess
from autochess.core import board
from autochess.ui import cli as main
from autochess.core import reconciliation
from autochess.core import simulation


class SpecialMoveTests(unittest.TestCase):
    def makePosition(self, fen):
        gameBoard = chess.Board(fen)
        self.assertTrue(gameBoard.is_valid(), fen)
        physicalBoard = board.createBoard()
        main.restorePhysicalBoard(physicalBoard, gameBoard)
        return physicalBoard, gameBoard

    def assertPhysicalMove(self, fen, uci, expectedPieces):
        physicalBoard, gameBoard = self.makePosition(fen)
        before = gameBoard.fen()
        history = list(gameBoard.move_stack)
        requestedMove = chess.Move.from_uci(uci)
        self.assertIn(requestedMove, gameBoard.legal_moves)

        simulation.simulatePhysicalMove(
            physicalBoard, gameBoard, uci[:2], uci[2:4], uci[4:] or None
        )

        # Verify the actual square changes, independently of the move detector.
        for square, piece in expectedPieces.items():
            x, y = board.squareToCoordinates(square)
            self.assertEqual(physicalBoard[y][x], piece, square)

        detectedMove = reconciliation.detectMove(physicalBoard, gameBoard)
        self.assertEqual(detectedMove, requestedMove)
        self.assertEqual(gameBoard.fen(), before)
        self.assertEqual(gameBoard.move_stack, history)

        gameBoard.push(detectedMove)
        self.assertEqual(reconciliation.compareBoards(physicalBoard, gameBoard), [])
        self.assertEqual(len(gameBoard.move_stack), len(history) + 1)

    def testOrdinaryCaptures(self):
        cases = [
            ("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1", "e4d5", {"e4": ".", "d5": "P"}),
            ("4k3/8/8/4p3/3P4/8/8/4K3 b - - 0 1", "e5d4", {"e5": ".", "d4": "p"}),
        ]
        for fen, uci, expected in cases:
            with self.subTest(move=uci):
                self.assertPhysicalMove(fen, uci, expected)

    def testCastlingBothSidesAndColors(self):
        cases = [
            ("w", "e1g1", {"e1": ".", "g1": "K", "h1": ".", "f1": "R"}),
            ("w", "e1c1", {"e1": ".", "c1": "K", "a1": ".", "d1": "R"}),
            ("b", "e8g8", {"e8": ".", "g8": "k", "h8": ".", "f8": "r"}),
            ("b", "e8c8", {"e8": ".", "c8": "k", "a8": ".", "d8": "r"}),
        ]
        for color, uci, expected in cases:
            with self.subTest(move=uci):
                self.assertPhysicalMove(f"r3k2r/8/8/8/8/8/8/R3K2R {color} KQkq - 0 1", uci, expected)

    def testEnPassantBothColors(self):
        cases = [
            ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2", "e5d6", {"e5": ".", "d5": ".", "d6": "P"}),
            ("4k3/8/8/8/3Pp3/8/8/4K3 b - d3 0 2", "e4d3", {"e4": ".", "d4": ".", "d3": "p"}),
        ]
        for fen, uci, expected in cases:
            with self.subTest(move=uci):
                self.assertPhysicalMove(fen, uci, expected)

    def testAllPromotionsIncludingCaptures(self):
        cases = [
            ("4k3/P7/8/8/8/8/8/4K3 w - - 0 1", "a7a8", True),
            ("4k3/8/8/8/8/8/p7/4K3 b - - 0 1", "a2a1", False),
            ("1r2k3/P7/8/8/8/8/8/4K3 w - - 0 1", "a7b8", True),
            ("4k3/8/8/8/8/8/p7/1R2K3 b - - 0 1", "a2b1", False),
        ]
        for fen, uci, white in cases:
            for promotion in "qrbn":
                with self.subTest(move=uci + promotion):
                    piece = promotion.upper() if white else promotion
                    self.assertPhysicalMove(fen, uci + promotion, {uci[:2]: ".", uci[2:4]: piece})

    def testIllegalSpecialMoves(self):
        cases = [
            ("4kr2/8/8/8/8/8/8/R3K2R w KQ - 0 1", "e1g1"),  # Through check
            ("4k3/8/8/8/8/8/8/R3K2R w - - 0 1", "e1g1"),  # No castling rights
            ("4k3/8/8/3pP3/8/8/8/4K3 w - - 0 2", "e5d6"),  # No en passant right
        ]
        for fen, uci in cases:
            with self.subTest(move=uci, fen=fen):
                physicalBoard, gameBoard = self.makePosition(fen)
                before = gameBoard.fen()
                simulation.simulatePhysicalMove(physicalBoard, gameBoard, uci[:2], uci[2:])
                self.assertIsNone(reconciliation.detectMove(physicalBoard, gameBoard))
                self.assertEqual(gameBoard.fen(), before)
                main.restorePhysicalBoard(physicalBoard, gameBoard)
                self.assertEqual(reconciliation.compareBoards(physicalBoard, gameBoard), [])

    def testPromotionValidationLeavesBoardsUnchanged(self):
        physicalBoard, gameBoard = self.makePosition("4k3/P7/8/8/8/8/8/4K3 w - - 0 1")
        before = deepcopy(physicalBoard)
        fen = gameBoard.fen()
        self.assertEqual(simulation.getPromotionChoices(gameBoard, "a7", "a8"), ["q", "r", "b", "n"])
        for invalid in [None, "k", "", "qq"]:
            with self.subTest(promotion=invalid):
                with self.assertRaises(ValueError):
                    simulation.simulatePhysicalMove(physicalBoard, gameBoard, "a7", "a8", invalid)
                self.assertEqual(physicalBoard, before)
                self.assertEqual(gameBoard.fen(), fen)

    def testIndependentDetectionOfIncompleteAndCompletedPlacements(self):
        # Build measured placements manually, without the special-move helper.
        cases = [
            ("4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1", "e1g1", lambda p: board.movePiece(p, "h1", "f1")),
            ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2", "e5d6", lambda p: board.removePiece(p, "d5")),
            ("4k3/P7/8/8/8/8/8/4K3 w - - 0 1", "a7a8n", lambda p: board.placePiece(p, "a8", "N")),
        ]
        for fen, uci, finishPhysicalMove in cases:
            with self.subTest(move=uci):
                physicalBoard, gameBoard = self.makePosition(fen)
                before = gameBoard.fen()
                board.movePiece(physicalBoard, uci[:2], uci[2:4])
                self.assertIsNone(reconciliation.detectMove(physicalBoard, gameBoard))
                finishPhysicalMove(physicalBoard)
                self.assertEqual(reconciliation.detectMove(physicalBoard, gameBoard).uci(), uci)
                self.assertEqual(gameBoard.fen(), before)

    def runInteractive(self, fen, inputs):
        gameBoard = chess.Board(fen)
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch("builtins.input", side_effect=inputs) as prompt:
            physicalBoard, result = main.runGame(gameBoard)
            self.assertEqual(prompt.call_count, len(inputs))
        return physicalBoard, result, output.getvalue()

    def testInteractiveConfirmationForSpecialMoves(self):
        cases = [
            ("4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1", ["e1", "g1", "y", "quit"], "e1g1"),
            ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2", ["e5", "d6", "y", "quit"], "e5d6"),
            # A lone knight and the two kings end the game immediately by insufficient material.
            ("4k3/P7/8/8/8/8/8/4K3 w - - 0 1", ["a7", "a8", "x", "n", "y"], "a7a8n"),
            ("4k3/P7/8/8/8/8/8/4K3 w - - 0 1", ["a7", "a8", "", "y", "quit"], "a7a8q"),
            ("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1", ["e4", "d5", "y", "quit"], "e4d5"),
        ]
        for fen, inputs, uci in cases:
            with self.subTest(move=uci):
                physicalBoard, gameBoard, output = self.runInteractive(fen, inputs)
                self.assertEqual([move.uci() for move in gameBoard.move_stack], [uci])
                self.assertIn(f"Move committed: {uci}", output)
                self.assertEqual(reconciliation.compareBoards(physicalBoard, gameBoard), [])

    def testInteractiveCancellationAndRecovery(self):
        cases = [
            ("4k3/P7/8/8/8/8/8/4K3 w - - 0 1", ["a7", "a8", "cancel", "quit"], "Promotion cancelled"),
            ("4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1", ["e1", "g1", "n", "1", "quit"], "Board synchronized"),
            ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2", ["e5", "d6", "n", "", "quit"], "Board synchronized"),
            ("4kr2/8/8/8/8/8/8/R3K2R w KQ - 0 1", ["e1", "g1", "1", "quit"], "No matching legal move"),
        ]
        for fen, inputs, message in cases:
            with self.subTest(inputs=inputs):
                physicalBoard, gameBoard, output = self.runInteractive(fen, inputs)
                self.assertIn(message, output)
                self.assertEqual(gameBoard.fen(), chess.Board(fen).fen())
                self.assertEqual(gameBoard.move_stack, [])
                self.assertEqual(reconciliation.compareBoards(physicalBoard, gameBoard), [])

    def testOrdinaryGameplayStillRecovers(self):
        physicalBoard, gameBoard, output = self.runInteractive(
            chess.STARTING_FEN, ["b2", "b4", "y", "b7", "b6", "y", "a2", "a1", "1", "quit"]
        )
        self.assertEqual([move.uci() for move in gameBoard.move_stack], ["b2b4", "b7b6"])
        self.assertIn("Board synchronized", output)
        self.assertEqual(reconciliation.compareBoards(physicalBoard, gameBoard), [])


if __name__ == "__main__":
    unittest.main()

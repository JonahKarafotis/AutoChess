import contextlib
import io
import unittest
from unittest.mock import Mock, patch

import chess
import chess.engine
from autochess.ai import coach
from autochess.ui import cli as main
from autochess.core import reconciliation


class CoachTests(unittest.TestCase):
    def analysis(self, cp=None, mate=None, outcome=None):
        return {"centipawns": cp, "mateIn": mate, "outcome": outcome,
                "bestMove": None, "depth": 12}

    def grade(self, before, after, color=chess.WHITE):
        return coach.gradeMove({"before": before, "after": after, "playerColor": color})

    def makeBoard(self, moves):
        gameBoard = chess.Board()
        for move in moves:
            gameBoard.push_uci(move)
        return gameBoard

    def makeInfo(self, board, move, whiteScore):
        relativeScore = whiteScore if board.turn == chess.WHITE else -whiteScore
        return {"score": chess.engine.PovScore(chess.engine.Cp(relativeScore), board.turn),
                "pv": [chess.Move.from_uci(move)], "depth": 12}

    def runInteractive(self, inputs, **kwargs):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch("builtins.input", side_effect=inputs) as prompt:
            physicalBoard, gameBoard = main.runGame(**kwargs)
            self.assertEqual(prompt.call_count, len(inputs))
        self.assertEqual(reconciliation.compareBoards(physicalBoard, gameBoard), [])
        return gameBoard, output.getvalue()

    def testClassificationBoundaries(self):
        cases = [(0, "Excellent"), (10, "Excellent"), (11, "Good"), (25, "Good"),
                 (26, "Inaccuracy"), (50, "Inaccuracy"), (51, "Mistake"),
                 (100, "Mistake"), (101, "Blunder"), (300, "Blunder")]
        for loss, classification in cases:
            with self.subTest(loss=loss):
                self.assertEqual(coach.classifyMove(loss), classification)
        for invalid in [-1, None]:
            with self.assertRaises(ValueError):
                coach.classifyMove(invalid)

    def testWhiteAndBlackLossCalculation(self):
        self.assertEqual(coach.calculateCentipawnLoss(30, -40, chess.WHITE), 70)
        self.assertEqual(coach.calculateCentipawnLoss(-30, 40, chess.BLACK), 70)
        self.assertEqual(coach.calculateCentipawnLoss(-40, -50, chess.WHITE), 10)
        self.assertEqual(coach.calculateCentipawnLoss(40, 50, chess.BLACK), 10)
        self.assertIsNone(coach.calculateCentipawnLoss(None, 10, chess.WHITE))

    def testImprovedEvaluationIsZeroLossForBothColors(self):
        self.assertEqual(coach.calculateCentipawnLoss(20, 50, chess.WHITE), 0)
        self.assertEqual(coach.calculateCentipawnLoss(-20, -50, chess.BLACK), 0)
        self.assertEqual(self.grade(self.analysis(cp=10), self.analysis(cp=12))["classification"], "Excellent")

    def testNumericGradesUseMovingPlayersPerspective(self):
        for color, before, after in [(chess.WHITE, 35, -10), (chess.BLACK, -35, 10)]:
            result = self.grade(self.analysis(cp=before), self.analysis(cp=after), color)
            self.assertEqual(result["centipawnLoss"], 45)
            self.assertEqual(result["classification"], "Inaccuracy")

    def testNewOpponentMateIsBlunderForEitherColor(self):
        for color, mate in [(chess.WHITE, -2), (chess.BLACK, 2)]:
            with self.subTest(color=color):
                result = self.grade(self.analysis(cp=0), self.analysis(mate=mate), color)
                self.assertEqual(result["classification"], "Blunder")
                self.assertIsNone(result["centipawnLoss"])

    def testFoundAndRetainedMateUseQualitativeGrade(self):
        for color, mate in [(chess.WHITE, 3), (chess.BLACK, -3)]:
            for before in [self.analysis(cp=20), self.analysis(mate=mate)]:
                with self.subTest(color=color, before=before):
                    result = self.grade(before, self.analysis(mate=mate), color)
                    self.assertEqual(result["classification"], "Excellent")
                    self.assertIsNone(result["centipawnLoss"])

    def testMissedMateAndReversedMate(self):
        result = self.grade(self.analysis(mate=2), self.analysis(cp=100))
        self.assertEqual(result["classification"], "Mistake")
        self.assertIsNone(result["centipawnLoss"])
        worse = self.grade(self.analysis(mate=2), self.analysis(mate=-1))
        self.assertEqual(worse["classification"], "Blunder")

    def testAlreadyLosingMateIsNotRated(self):
        for after in [self.analysis(mate=2), self.analysis(cp=50)]:
            result = self.grade(self.analysis(mate=3), after, chess.BLACK)
            self.assertEqual(result["classification"], "Not rated")
            self.assertIsNone(result["centipawnLoss"])

    def testExactGameResultsAreHandled(self):
        win = self.analysis(outcome={"winner": "Black", "reason": "CHECKMATE", "result": "0-1"})
        result = self.grade(self.analysis(mate=-1), win, chess.BLACK)
        self.assertEqual(result["classification"], "Excellent")
        self.assertIsNone(result["centipawnLoss"])
        self.assertIn("winning move", result["feedback"])
        draw = self.analysis(cp=0, outcome={"winner": None, "reason": "STALEMATE", "result": "1/2-1/2"})
        result = self.grade(self.analysis(cp=120), draw)
        self.assertEqual(result["centipawnLoss"], 120)
        self.assertEqual(result["classification"], "Blunder")
        self.assertEqual(self.grade(self.analysis(mate=2), draw)["classification"], "Mistake")

    def testReviewBoardFindsMostRecentMoveByRequestedColor(self):
        gameBoard = self.makeBoard(["e2e4", "e7e5", "g1f3", "b8c6"])
        original = gameBoard.fen()
        white = coach.getReviewBoard(gameBoard, chess.WHITE)
        black = coach.getReviewBoard(gameBoard, chess.BLACK)
        latest = coach.getReviewBoard(gameBoard)
        self.assertEqual(white.peek().uci(), "g1f3")
        self.assertEqual(black.peek().uci(), "b8c6")
        self.assertEqual(latest.peek().uci(), "b8c6")
        self.assertEqual(gameBoard.fen(), original)
        self.assertEqual(len(gameBoard.move_stack), 4)
        self.assertIsNone(coach.getReviewBoard(self.makeBoard(["e2e4"]), chess.BLACK))

    def testCoachingAlternativeUsesLegalPositionBeforeMove(self):
        gameBoard = self.makeBoard(["a2a4", "e7e5"])
        originalFen = gameBoard.fen()
        process = Mock()
        process.analyse.side_effect = lambda board, *args, **kwargs: self.makeInfo(
            board, "e2e4" if not board.move_stack else "e7e5", 30 if not board.move_stack else -15)

        result = coach.coachLastMove(process, gameBoard, chess.WHITE)
        self.assertEqual(result["moveSan"], "a4")
        self.assertEqual(result["classification"], "Inaccuracy")
        self.assertEqual(result["centipawnLoss"], 45)
        self.assertIn("Consider e4", result["advice"])
        self.assertIn("central square", result["advice"])
        self.assertEqual(gameBoard.fen(), originalFen)
        self.assertEqual(len(gameBoard.move_stack), 2)
        self.assertEqual(process.analyse.call_count, 2)

    def testRecommendedMoveMatchesActualMove(self):
        process = Mock()
        gameBoard = self.makeBoard(["e2e4"])
        process.analyse.side_effect = lambda board, *args, **kwargs: self.makeInfo(
            board, "e2e4" if not board.move_stack else "e7e5", 30)
        result = coach.coachLastMove(process, gameBoard)
        self.assertEqual(result["classification"], "Excellent")
        self.assertIn("You played Stockfish's recommended move", result["advice"])

    def testAlternativeDescriptionsReflectChessFacts(self):
        cases = [(chess.Board(), "e2e4", "central square"),
                 (self.makeBoard(["e2e4", "d7d5"]), "e4d5", "captures a pawn"),
                 (chess.Board("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1"), "e5d6", "captures a pawn"),
                 (chess.Board("4k3/P7/8/8/8/8/8/4K3 w - - 0 1"), "a7a8q", "promotes to a queen"),
                 (chess.Board("4k3/8/8/8/8/8/8/4K2R w K - 0 1"), "e1g1", "castles the king"),
                 (self.makeBoard(["f2f3", "e7e5", "g2g4"]), "d8h4", "gives check")]
        for board, uci, phrase in cases:
            with self.subTest(move=uci):
                move = chess.Move.from_uci(uci)
                self.assertIn(move, board.legal_moves)
                self.assertIn(phrase, coach.describeAlternative(board, move))

    def testCoachUsesLastHumanMoveAfterStockfishReplied(self):
        process = Mock()
        process.play.return_value.move = chess.Move.from_uci("e7e5")
        process.analyse.side_effect = lambda board, *args, **kwargs: self.makeInfo(
            board, "e2e4" if not board.move_stack else "e7e5", 30 if not board.move_stack else -15)
        gameBoard, output = self.runInteractive(["a2", "a4", "y", "coach", "", "coach", "quit"], stockfish=process)
        self.assertEqual([move.uci() for move in gameBoard.move_stack], ["a2a4", "e7e5"])
        self.assertEqual(output.count("Coaching (White): a4 (a2a4)"), 2)
        self.assertEqual(output.count("Classification: Inaccuracy"), 2)
        self.assertIn("Estimated centipawn loss: 45", output)
        self.assertIn("Showing previous coaching result for this move", output)
        process.play.assert_called_once()
        self.assertEqual(process.analyse.call_count, 2)
        process.quit.assert_not_called()

    def testNewMoveGetsNewCoachingResult(self):
        process = Mock()
        moves = {0: "e2e4", 1: "e7e5", 2: "g1f3", 3: "b8c6"}
        process.analyse.side_effect = lambda board, *args, **kwargs: self.makeInfo(
            board, moves[len(board.move_stack)], 20)
        with patch("autochess.ai.engine.startEngine", return_value=process) as start, patch("autochess.ai.engine.stopEngine") as stop:
            gameBoard, output = self.runInteractive(["e2", "e4", "y", "coach", "coach",
                                                     "e7", "e5", "y", "coach", "quit"])
        self.assertEqual(len(gameBoard.move_stack), 2)
        self.assertEqual(output.count("Coaching (White): e4"), 2)
        self.assertIn("Coaching (Black): e5", output)
        self.assertEqual(process.analyse.call_count, 4)
        self.assertEqual(start.call_count, 2)
        self.assertEqual(stop.call_count, 2)

    def testCoachReviewsBlackHumanAndNotEngineMove(self):
        process = Mock()
        process.play.return_value.move = chess.Move.from_uci("g1f3")
        gameBoard = self.makeBoard(["e2e4", "a7a5"])
        process.analyse.side_effect = lambda board, *args, **kwargs: self.makeInfo(
            board, "e7e5" if len(board.move_stack) == 1 else "g1f3",
            10 if len(board.move_stack) == 1 else 70)
        result, output = self.runInteractive(["", "coach", "quit"], stockfish=process,
                                             humanColor=chess.BLACK, gameBoard=gameBoard)
        self.assertEqual(len(result.move_stack), 3)
        self.assertIn("Coaching (Black): a5 (a7a5)", output)
        self.assertIn("Classification: Mistake", output)
        self.assertIn("Estimated centipawn loss: 60", output)

    def testNoHumanMoveYetDoesNotRequestAnalysis(self):
        process = Mock()
        process.play.return_value.move = chess.Move.from_uci("e2e4")
        _, output = self.runInteractive(["", "coach", "quit"], stockfish=process, humanColor=chess.BLACK)
        self.assertIn("No committed move to coach yet", output)
        process.analyse.assert_not_called()

    def testTwoPlayerCoachUsesLatestMoveAndTemporaryEngine(self):
        process = Mock()
        process.analyse.side_effect = lambda board, *args, **kwargs: self.makeInfo(
            board, "e7e5" if board.turn == chess.BLACK else "g1f3", 10)
        gameBoard = self.makeBoard(["e2e4", "e7e5"])
        with patch("autochess.ai.engine.startEngine", return_value=process) as start, patch("autochess.ai.engine.stopEngine") as stop:
            _, output = self.runInteractive(["coach", "quit"], gameBoard=gameBoard)
        start.assert_called_once()
        stop.assert_called_once_with(process)
        self.assertIn("Coaching (Black): e5 (e7e5)", output)

    def testCoachFailureDoesNotCommitOrStopGame(self):
        process = Mock()
        gameBoard = self.makeBoard(["e2e4", "e7e5"])
        process.analyse.side_effect = chess.engine.EngineError("Coaching search failed")
        with patch("autochess.ai.engine.startEngine", return_value=process), patch("autochess.ai.engine.stopEngine") as stop:
            result, output = self.runInteractive(["coach", "g1", "f3", "y", "quit"], gameBoard=gameBoard)
        stop.assert_called_once_with(process)
        self.assertIn("Unable to analyze position: Coaching search failed", output)
        self.assertEqual(len(result.move_stack), 3)


if __name__ == "__main__":
    unittest.main()

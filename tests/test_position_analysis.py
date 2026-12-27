import contextlib
import io
import unittest
from unittest.mock import Mock, patch

import chess
import chess.engine
from autochess.ai import engine
from autochess.ui import cli as main
from autochess.core import reconciliation


class PositionAnalysisTests(unittest.TestCase):
    def makeInfo(self, move, score, turn=chess.WHITE, depth=12):
        return {"score": chess.engine.PovScore(score, turn),
                "pv": [chess.Move.from_uci(move)], "depth": depth}

    def runInteractive(self, inputs, **kwargs):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch("builtins.input", side_effect=inputs) as prompt:
            physicalBoard, gameBoard = main.runGame(**kwargs)
            self.assertEqual(prompt.call_count, len(inputs))
        self.assertEqual(reconciliation.compareBoards(physicalBoard, gameBoard), [])
        return gameBoard, output.getvalue()

    def testCentipawnAnalysisDoesNotCommitOrReconfigureDifficulty(self):
        process = Mock()
        process.analyse.return_value = self.makeInfo("e2e4", chess.engine.Cp(35))
        gameBoard = chess.Board()
        result = engine.analyzePosition(process, gameBoard, thinkTime=0.25)
        self.assertEqual(result, {"centipawns": 35, "mateIn": None,
                                 "bestMove": chess.Move.from_uci("e2e4"), "depth": 12, "outcome": None})
        self.assertEqual(gameBoard.fen(), chess.STARTING_FEN)
        self.assertEqual(gameBoard.move_stack, [])
        process.analyse.assert_called_once_with(gameBoard, chess.engine.Limit(time=0.25),
                                                options={"UCI_LimitStrength": False, "Skill Level": 20})
        process.configure.assert_not_called()
        process.play.assert_not_called()

    def testBlackPerspectiveIsConvertedToWhite(self):
        gameBoard = chess.Board()
        gameBoard.push_uci("e2e4")
        process = Mock()
        for blackScore, expected in [(42, -42), (-17, 17), (0, 0)]:
            with self.subTest(blackScore=blackScore):
                process.analyse.return_value = self.makeInfo("e7e5", chess.engine.Cp(blackScore), chess.BLACK)
                self.assertEqual(engine.analyzePosition(process, gameBoard)["centipawns"], expected)

    def testMateScoresAreSignedAndNotConvertedToCentipawns(self):
        gameBoard = chess.Board()
        gameBoard.push_uci("e2e4")
        process = Mock()
        for mate, expected in [(3, -3), (-2, 2)]:
            with self.subTest(mate=mate):
                process.analyse.return_value = self.makeInfo("e7e5", chess.engine.Mate(mate), chess.BLACK)
                result = engine.analyzePosition(process, gameBoard)
                self.assertIsNone(result["centipawns"])
                self.assertEqual(result["mateIn"], expected)

    def testTerminalPositionsHaveExactOutcomeWithoutSearching(self):
        process = Mock()
        cases = [("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1", "1-0", None),
                 ("4k3/8/8/8/8/8/8/4K3 w - - 0 1", "1/2-1/2", 0)]
        for fen, result, cp in cases:
            with self.subTest(fen=fen):
                analysis = engine.analyzePosition(process, chess.Board(fen))
                self.assertEqual(analysis["outcome"]["result"], result)
                self.assertEqual(analysis["centipawns"], cp)
                self.assertIsNone(analysis["mateIn"])
                self.assertIsNone(analysis["bestMove"])
        process.analyse.assert_not_called()

    def testClaimableDrawPositionCanStillBeAnalyzed(self):
        gameBoard = chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 100 51")
        process = Mock()
        process.analyse.return_value = self.makeInfo("a1a2", chess.engine.Cp(500))
        result = engine.analyzePosition(process, gameBoard)
        self.assertIsNone(result["outcome"])
        process.analyse.assert_called_once()

    def testInvalidAnalysisTimes(self):
        process = Mock()
        for time in [0, -1, True, "fast", float("inf"), float("nan")]:
            with self.subTest(time=time), self.assertRaises(ValueError):
                engine.analyzePosition(process, chess.Board(), time)
        process.analyse.assert_not_called()

    def testMissingScoreAndMissingOrIllegalRecommendation(self):
        process = Mock()
        cases = [{}, {"score": chess.engine.PovScore(chess.engine.Cp(20), chess.WHITE)},
                 self.makeInfo("e2e5", chess.engine.Cp(20)),
                 self.makeInfo("e2e4", chess.engine.Mate(0))]
        for info in cases:
            with self.subTest(info=info), self.assertRaises(RuntimeError):
                process.analyse.return_value = info
                engine.analyzePosition(process, chess.Board())

    def testLastMoveAnalysisUsesBeforeAndAfterPositionsAndPreservesHistory(self):
        gameBoard = chess.Board()
        gameBoard.push_uci("e2e4")
        gameBoard.push_uci("e7e5")
        originalFen = gameBoard.fen()
        originalMoves = list(gameBoard.move_stack)
        process = Mock()
        observations = []

        def analyze(board, *args, **kwargs):
            observations.append((board.fen(), list(board.move_stack)))
            if board.turn == chess.BLACK:
                return self.makeInfo("c7c5", chess.engine.Cp(-25), chess.BLACK)
            return self.makeInfo("g1f3", chess.engine.Cp(40))

        process.analyse.side_effect = analyze
        result = engine.analyzeLastMove(process, gameBoard)
        self.assertEqual(result["move"].uci(), "e7e5")
        self.assertEqual(result["moveSan"], "e5")
        self.assertEqual(result["playerColor"], chess.BLACK)
        self.assertEqual(result["bestMoveSan"], "c5")
        self.assertEqual(result["before"]["centipawns"], 25)
        self.assertEqual(result["after"]["centipawns"], 40)
        self.assertEqual(observations[0][1], originalMoves[:-1])
        self.assertEqual(observations[1], (originalFen, originalMoves))
        self.assertEqual(gameBoard.fen(), originalFen)
        self.assertEqual(gameBoard.move_stack, originalMoves)

    def testLastMoveCanBeCheckmate(self):
        gameBoard = chess.Board()
        for move in ["f2f3", "e7e5", "g2g4", "d8h4"]:
            gameBoard.push_uci(move)
        process = Mock()
        process.analyse.return_value = self.makeInfo("d8h4", chess.engine.Mate(1), chess.BLACK)
        result = engine.analyzeLastMove(process, gameBoard)
        self.assertEqual(result["moveSan"], "Qh4#")
        self.assertEqual(result["before"]["mateIn"], -1)
        self.assertEqual(result["after"]["outcome"]["result"], "0-1")
        process.analyse.assert_called_once()

    def testNoMoveToReviewDoesNotStartEngine(self):
        process = Mock()
        self.assertIsNone(engine.analyzeLastMove(process, chess.Board()))
        process.analyse.assert_not_called()
        with patch("autochess.ai.engine.startEngine") as start:
            _, output = self.runInteractive(["review", "quit"])
        start.assert_not_called()
        self.assertIn("No committed move to review", output)

    def testAnalysisAndReviewKeepPendingStockfishReply(self):
        process = Mock()
        process.play.return_value.move = chess.Move.from_uci("e7e5")
        process.analyse.side_effect = [
            self.makeInfo("e2e4", chess.engine.Cp(25)),
            self.makeInfo("c7c5", chess.engine.Cp(-20), chess.BLACK),
            self.makeInfo("e2e4", chess.engine.Cp(25)),
            self.makeInfo("c7c5", chess.engine.Cp(-20), chess.BLACK),
        ]
        gameBoard, output = self.runInteractive(["analyze", "e2", "e4", "y", "analyze", "review", "", "quit"], stockfish=process)
        self.assertEqual([move.uci() for move in gameBoard.move_stack], ["e2e4", "e7e5"])
        self.assertIn("Evaluation: +0.25 (White advantage)", output)
        self.assertIn("Best move: c5 (c7c5)", output)
        self.assertIn("Last move (White): e4 (e2e4)", output)
        self.assertIn("Evaluation before: +0.25", output)
        self.assertIn("Evaluation after:  +0.20", output)
        self.assertIn("Best move before: e4", output)
        self.assertEqual(output.count("Stockfish selected: e5 (e7e5)"), 3)
        process.play.assert_called_once()
        process.configure.assert_not_called()
        process.quit.assert_not_called()

    def testTwoPlayerAnalysisStartsAndStopsTemporaryEngine(self):
        process = Mock()
        process.analyse.return_value = self.makeInfo("e2e4", chess.engine.Cp(15))
        with patch("autochess.ai.engine.startEngine", return_value=process) as start, patch("autochess.ai.engine.stopEngine") as stop:
            gameBoard, output = self.runInteractive(["analyze", "quit"])
        start.assert_called_once_with()
        stop.assert_called_once_with(process)
        self.assertIn("Best move: e4 (e2e4)", output)
        self.assertEqual(gameBoard.move_stack, [])

    def testAnalysisFailureDoesNotEndTwoPlayerGame(self):
        with patch("autochess.ai.engine.startEngine", side_effect=FileNotFoundError("Missing Stockfish")):
            gameBoard, output = self.runInteractive(["analyze", "e2", "e4", "y", "quit"])
        self.assertIn("Unable to analyze position: Missing Stockfish", output)
        self.assertEqual(len(gameBoard.move_stack), 1)

    def testAnalysisFailureStopsTemporaryEngine(self):
        process = Mock()
        process.analyse.side_effect = chess.engine.EngineError("Analysis failed")
        with patch("autochess.ai.engine.startEngine", return_value=process), patch("autochess.ai.engine.stopEngine") as stop:
            gameBoard, output = self.runInteractive(["analyze", "quit"])
        stop.assert_called_once_with(process)
        self.assertIn("Unable to analyze position: Analysis failed", output)
        self.assertEqual(gameBoard.move_stack, [])


if __name__ == "__main__":
    unittest.main()

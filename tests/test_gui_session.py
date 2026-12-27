import unittest

import chess
from autochess.training import openings
from autochess.training import puzzles
from autochess.ui.session import BoardSession


class BoardSessionTests(unittest.TestCase):
    def play(self, session, uci, reply=False, accepted=True):
        result = session.submitMove(chess.Move.from_uci(uci), reply)
        self.assertEqual(result.accepted, accepted, result.message)
        self.assertTrue(session.synchronized)

    def testLegalAndIllegalMoves(self):
        session = BoardSession()
        self.play(session, "e2e5", accepted=False)
        self.assertEqual(session.logicalBoard.fen(), chess.Board().fen())
        self.play(session, "e2e4")
        self.play(session, "e4e5", accepted=False)
        self.play(session, "e7e5")
        self.assertEqual(len(session.logicalBoard.move_stack), 2)

    def testComputerTurnCannotBePlayedByHuman(self):
        session = BoardSession("stockfish", humanColor=chess.BLACK)
        self.assertTrue(session.needsReply)
        self.play(session, "e2e4", accepted=False)
        self.play(session, "e2e4", reply=True)
        self.play(session, "e7e5", reply=True, accepted=False)
        self.play(session, "e7e5")
        self.assertTrue(session.needsReply)

    def testSpecialMoves(self):
        for fen, uci in (
            ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "e1g1"),
            ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5d6"),
            ("4k3/P7/8/8/8/8/8/4K3 w - - 0 1", "a7a8n"),
        ):
            with self.subTest(move=uci):
                self.play(BoardSession(gameBoard=chess.Board(fen)), uci)

    def testGameOver(self):
        session = BoardSession()
        for move in ("f2f3", "e7e5", "g2g4", "d8h4"):
            self.play(session, move)
        self.assertTrue(session.finished)
        self.assertEqual(session.outcome["result"], "0-1")
        self.play(session, "a2a3", accepted=False)

    def testDrawClaim(self):
        session = BoardSession()
        self.assertFalse(session.claimDraw())
        for move in ("g1f3", "g8f6", "f3g1", "f6g8") * 2:
            self.play(session, move)
        self.assertTrue(session.claimDraw())
        self.assertEqual(session.outcome["result"], "1/2-1/2")

    def testAllStarterPuzzles(self):
        for puzzle in puzzles.loadPuzzles(puzzles.STARTER_PATH):
            with self.subTest(puzzle=puzzle.puzzleId):
                session = BoardSession("puzzles", puzzle=puzzle)
                self.assertTrue(session.playerTurn)
                self.assertIn("Move the piece", session.hint())
                while not session.finished:
                    self.play(session, session.expectedMove.uci(), reply=session.needsReply)
                self.assertTrue(session.completed)
                self.assertEqual(session.hints, 1)

    def testPuzzleRejectsLegalButWrongMove(self):
        puzzle = next(p for p in puzzles.loadPuzzles(puzzles.STARTER_PATH) if p.puzzleId == "local-fools-mate")
        session = BoardSession("puzzles", puzzle=puzzle)
        before = session.logicalBoard.fen()
        self.play(session, "a7a6", accepted=False)
        self.assertEqual(session.logicalBoard.fen(), before)
        self.assertEqual(session.wrongMoves, 1)
        self.play(session, "d8h4")
        self.assertTrue(session.completed)

    def testOpeningSidesAndGuidedRecall(self):
        opening = next(o for o in openings.loadOpenings(openings.STARTER_PATH) if o.name == "Italian Game")
        for side in ("white", "black", "both"):
            with self.subTest(side=side):
                session = BoardSession("openings", opening=opening, side=side, trainingMode="recall")
                self.assertEqual(session.guidedMove(), "")
                self.assertEqual(session.revealLine(), opening.pgn)
                while not session.finished:
                    self.play(session, session.expectedMove.uci(), reply=session.needsReply)
                self.assertTrue(session.completed)
        session = BoardSession("openings", opening=opening, trainingMode="guided")
        self.assertIn("e2e4", session.guidedMove())
        self.play(session, "d2d4", accepted=False)
        self.assertEqual(session.wrongMoves, 1)
        self.assertEqual(session.index, 0)


if __name__ == "__main__":
    unittest.main()

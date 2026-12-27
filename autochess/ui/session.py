"""GUI-independent controller for simulated play and training sessions."""

from dataclasses import dataclass

import chess
from autochess.ai import coach
from autochess.core import board, game, reconciliation, simulation
from autochess.training import openings, puzzles


@dataclass(frozen=True)
class MoveResult:
    accepted: bool
    message: str


class BoardSession:
    def __init__(self, mode="two-player", gameBoard=None, humanColor=chess.WHITE,
                 difficulty="casual", puzzle=None, opening=None, side="white", trainingMode="guided"):
        self.mode = mode
        self.puzzle = puzzle
        self.opening = opening
        self.humanColor = humanColor
        self.difficulty = difficulty
        self.side = side
        self.trainingMode = trainingMode
        self.index = 0
        if mode == "puzzles":
            self.logicalBoard = puzzle.startingBoard()
            self.index = 1
            self.humanColor = self.logicalBoard.turn
        else:
            self.logicalBoard = gameBoard.copy() if gameBoard is not None else chess.Board()
        self.physicalBoard = board.createBoard()
        reconciliation.restorePhysicalBoard(self.physicalBoard, self.logicalBoard)
        self.outcome = game.getGameOutcome(self.logicalBoard) if self.isGame else None
        self.finished = self.outcome is not None
        self.completed = False
        self.wrongMoves = 0
        self.hints = 0
        self.stepHints = 0
        self.recorded = False

    @property
    def isGame(self):
        return self.mode in ("stockfish", "two-player")

    @property
    def expectedMove(self):
        moves = self.puzzle.moves if self.mode == "puzzles" else self.opening.moves if self.mode == "openings" else ()
        return moves[self.index] if self.index < len(moves) and not self.finished else None

    @property
    def playerTurn(self):
        if self.finished:
            return False
        if self.mode in ("stockfish", "puzzles"):
            return self.logicalBoard.turn == self.humanColor
        if self.mode == "openings":
            return openings.isPlayerTurn(self.logicalBoard, self.side)
        return True

    @property
    def needsReply(self):
        return not self.finished and not self.playerTurn

    @property
    def synchronized(self):
        return not reconciliation.compareBoards(self.physicalBoard, self.logicalBoard)

    def submitMove(self, move, reply=False):
        """Simulate placement, independently detect it, and commit only an accepted move."""
        if self.finished or (reply and self.playerTurn) or (not reply and not self.playerTurn):
            return MoveResult(False, "It is not that player's turn.")
        expected = self.expectedMove
        uci = move.uci()
        try:
            simulation.simulatePhysicalMove(self.physicalBoard, self.logicalBoard, uci[:2], uci[2:4], uci[4:] or None)
        except ValueError as error:
            return MoveResult(False, str(error))
        detected = reconciliation.detectMove(self.physicalBoard, self.logicalBoard)
        if detected is None or detected != move:
            reconciliation.restorePhysicalBoard(self.physicalBoard, self.logicalBoard)
            if not self.isGame and not reply:
                self.wrongMoves += 1
            return MoveResult(False, "No matching legal move. Board restored.")

        if self.mode == "puzzles" and not reply:
            accepted = puzzles.isCorrectMove(self.logicalBoard, detected, expected)
        else:
            accepted = self.isGame or detected == expected
        if not accepted:
            notation = self.logicalBoard.san(detected)
            reconciliation.restorePhysicalBoard(self.physicalBoard, self.logicalBoard)
            if not reply:
                self.wrongMoves += 1
            message = (f"{notation} is legal, but outside the selected opening line."
                       if self.mode == "openings" else "Incorrect solution. Try again or request a hint.")
            return MoveResult(False, message)

        san = self.logicalBoard.san(detected)
        self.logicalBoard.push(detected)
        self.stepHints = 0
        if self.isGame:
            self.outcome = game.getGameOutcome(self.logicalBoard)
            self.finished = self.outcome is not None
        else:
            self.index += 1
            moves = self.puzzle.moves if self.mode == "puzzles" else self.opening.moves
            self.completed = self.index == len(moves) or (self.mode == "puzzles" and self.logicalBoard.is_checkmate())
            self.finished = self.completed
        return MoveResult(True, f"{'Opponent' if reply else 'Played'}: {san}")

    def claimDraw(self):
        if not self.isGame or self.finished or not self.playerTurn:
            return False
        self.outcome = game.getClaimableDraw(self.logicalBoard)
        self.finished = self.outcome is not None
        return self.finished

    def hint(self):
        move = self.expectedMove
        if move is None or not self.playerTurn:
            return "No hint is available right now."
        self.hints += 1
        self.stepHints += 1
        if self.stepHints == 1:
            return f"Move the piece on {chess.square_name(move.from_square)}."
        return f"Play {self.logicalBoard.san(move)} ({move.uci()}). {coach.describeAlternative(self.logicalBoard, move, 'This is the recorded training move.')}"

    def guidedMove(self):
        move = self.expectedMove
        if self.mode != "openings" or self.trainingMode != "guided" or move is None or not self.playerTurn:
            return ""
        return f"Play {self.logicalBoard.san(move)} ({move.uci()}). {coach.describeAlternative(self.logicalBoard, move, 'This move is part of the selected opening line.')}"

    def revealLine(self):
        if self.mode != "openings":
            return "No opening line in this mode."
        self.hints += 1
        return self.opening.pgn

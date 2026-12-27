"""Read and save the moves that have been committed to the logical board."""

from datetime import datetime
from pathlib import Path
from uuid import uuid4

import chess.pgn
from autochess.core import game
from autochess.paths import GAMES_DIRECTORY


def formatMoveHistory(gameBoard):
    # Replay from the initial position so SAN (such as Nf3 or O-O) is correct.
    replayBoard = gameBoard.root()
    history = []

    for move in gameBoard.move_stack:
        if replayBoard.turn == chess.WHITE:
            history.append(f"{replayBoard.fullmove_number}.")
        elif not history:
            history.append(f"{replayBoard.fullmove_number}...")

        history.append(replayBoard.san(move))
        replayBoard.push(move)

    return " ".join(history)


def saveGame(gameBoard, outcome=None, whiteName="White", blackName="Black",
             difficulty=None, directory=GAMES_DIRECTORY):
    # The PGN is built from committed moves, not the simulated physical board.
    pgnGame = chess.pgn.Game.from_board(gameBoard)
    if outcome is None:
        outcome = game.getGameOutcome(gameBoard)

    now = datetime.now()
    pgnGame.headers["Event"] = "AutoChess"
    pgnGame.headers["Site"] = "Local"
    pgnGame.headers["Date"] = now.strftime("%Y.%m.%d")
    pgnGame.headers["White"] = whiteName
    pgnGame.headers["Black"] = blackName
    pgnGame.headers["Result"] = outcome["result"] if outcome is not None else "*"
    pgnGame.headers["Termination"] = "normal" if outcome is not None else "unterminated"
    pgnGame.headers["AutoChessReason"] = outcome["reason"] if outcome is not None else "UNFINISHED"

    if difficulty is not None:
        pgnGame.headers["AutoChessDifficulty"] = difficulty.title()

    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    filename = f"AutoChess_{now:%Y%m%d_%H%M%S}_{uuid4().hex[:8]}.pgn"
    filePath = directory / filename

    # Exclusive creation avoids accidentally overwriting a saved game.
    with filePath.open("x", encoding="utf-8") as file:
        print(pgnGame, file=file, end="\n\n")

    return filePath

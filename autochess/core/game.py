import chess


def getGameOutcome(gameBoard):
    # Automatic outcomes only; claimable draws require a player decision.
    outcome = gameBoard.outcome(claim_draw=False)

    if outcome is None:
        return None

    winner = None
    if outcome.winner is not None:
        winner = "White" if outcome.winner == chess.WHITE else "Black"

    return {
        "winner": winner,
        "reason": outcome.termination.name,
        "result": outcome.result()
    }


def getClaimableDraw(gameBoard):
    # This initial policy supports claims already established by the current
    # position, not claims based on a proposed, unplayed move.
    if getGameOutcome(gameBoard) is not None:
        return None

    if gameBoard.is_fifty_moves():
        reason = "FIFTY_MOVES"
    elif gameBoard.is_repetition(3):
        reason = "THREEFOLD_REPETITION"
    else:
        return None

    return {"winner": None, "reason": reason, "result": "1/2-1/2"}


def playMove(gameBoard, startSquare, endSquare):
    if getGameOutcome(gameBoard) is not None:
        return False

    move = chess.Move.from_uci(startSquare + endSquare)

    if move in gameBoard.legal_moves:
        gameBoard.push(move)
        return True

    return False


if __name__ == "__main__":
    gameBoard = chess.Board()

    print(playMove(gameBoard, "e2", "e5"))  # False
    print(playMove(gameBoard, "e2", "e4"))  # True
    print(playMove(gameBoard, "e7", "e5"))  # True

    print(gameBoard)

"""Turn Stockfish evaluations into simple, color-aware coaching feedback."""

import chess
from autochess.ai import engine


# Prototype thresholds, measured in centipawns of estimated advantage lost.
MOVE_THRESHOLDS = [(10, "Excellent"), (25, "Good"), (50, "Inaccuracy"),
                   (100, "Mistake")]


def calculateCentipawnLoss(beforeScore, afterScore, playerColor):
    # Both scores are already from White's perspective.
    if beforeScore is None or afterScore is None:
        return None

    if playerColor == chess.WHITE:
        loss = beforeScore - afterScore
    else:
        loss = afterScore - beforeScore

    # Independent searches can find an improvement. Do not report negative loss.
    return max(0, loss)


def classifyMove(centipawnLoss):
    if centipawnLoss is None or centipawnLoss < 0:
        raise ValueError("Move classification requires a nonnegative centipawn loss.")

    for limit, classification in MOVE_THRESHOLDS:
        if centipawnLoss <= limit:
            return classification

    return "Blunder"


def getMateStatus(analysis, playerColor):
    """Return 1 for a reported/actual win, -1 for a loss, or 0 otherwise."""
    outcome = analysis["outcome"]
    if outcome is not None:
        if outcome["winner"] is None:
            return 0
        playerName = "White" if playerColor == chess.WHITE else "Black"
        return 1 if outcome["winner"] == playerName else -1

    mate = analysis["mateIn"]
    if mate is None:
        return 0

    matingColor = chess.WHITE if mate > 0 else chess.BLACK
    return 1 if matingColor == playerColor else -1


def gradeMove(moveAnalysis):
    before = moveAnalysis["before"]
    after = moveAnalysis["after"]
    color = moveAnalysis["playerColor"]
    beforeMate = getMateStatus(before, color)
    afterMate = getMateStatus(after, color)

    # Mate scores and decisive game results are not centipawn values. Compare
    # their qualitative status rather than inventing a large numerical penalty.
    if afterMate == 1:
        if after["outcome"] is not None:
            message = "You delivered the winning move."
        elif beforeMate == 1:
            message = "Your move retains a forced mate according to Stockfish."
        else:
            message = "Stockfish now reports a forced mate in your favor."
        return {"classification": "Excellent", "centipawnLoss": None, "feedback": message}

    if afterMate == -1 and beforeMate != -1:
        return {"classification": "Blunder", "centipawnLoss": None,
                "feedback": "Your move leaves a winning mate for the opponent according to Stockfish."}

    if beforeMate == 1:
        return {"classification": "Mistake", "centipawnLoss": None,
                "feedback": "Stockfish no longer reports the forced mate you had before this move."}

    if beforeMate == -1:
        message = ("Stockfish still reports a forced mate against you."
                   if afterMate == -1 else "Stockfish no longer reports a forced mate against you.")
        return {"classification": "Not rated", "centipawnLoss": None,
                "feedback": message + " A centipawn comparison is not available."}

    loss = calculateCentipawnLoss(before["centipawns"], after["centipawns"], color)
    classification = classifyMove(loss)
    feedback = {
        "Excellent": "Your move preserved or improved your estimated position.",
        "Good": "Your move gives up only a small amount of estimated advantage.",
        "Inaccuracy": "The engine found a stronger alternative. Look for improvements before committing.",
        "Mistake": "Your move gives up a noticeable amount of estimated advantage.",
        "Blunder": "Your move gives up a substantial amount of estimated advantage. Check the alternative carefully."
    }[classification]

    return {"classification": classification, "centipawnLoss": loss, "feedback": feedback}


def describeAlternative(previousBoard, move, fallback="Stockfish prefers this continuation at the current search limit."):
    """Explain directly observable features of a recommended legal move."""
    features = []
    if previousBoard.is_castling(move):
        features.append("castles the king")
    if previousBoard.is_capture(move):
        captured = (chess.PAWN if previousBoard.is_en_passant(move)
                    else previousBoard.piece_type_at(move.to_square))
        features.append(f"captures a {chess.piece_name(captured)}")
    if move.promotion is not None:
        features.append(f"promotes to a {chess.piece_name(move.promotion)}")
    if previousBoard.gives_check(move):
        features.append("gives check")
    if move.to_square in (chess.D4, chess.E4, chess.D5, chess.E5):
        features.append("occupies a central square")

    if not features:
        return fallback
    return "This move " + " and ".join(features) + "."


def getReviewBoard(gameBoard, playerColor=None):
    """Find the position immediately after the last move by the chosen player."""
    reviewBoard = gameBoard.copy()
    while reviewBoard.move_stack:
        # The last mover has the opposite color of the current turn.
        if playerColor is None or reviewBoard.turn != playerColor:
            return reviewBoard
        reviewBoard.pop()
    return None


def coachLastMove(stockfish, gameBoard, playerColor=None, thinkTime=engine.DEFAULT_ANALYSIS_TIME):
    reviewBoard = getReviewBoard(gameBoard, playerColor)
    if reviewBoard is None:
        return None

    moveAnalysis = engine.analyzeLastMove(stockfish, reviewBoard, thinkTime)
    grade = gradeMove(moveAnalysis)

    previousBoard = reviewBoard.copy()
    previousBoard.pop()
    bestMove = moveAnalysis["before"]["bestMove"]
    advice = None
    if bestMove is not None:
        if bestMove == moveAnalysis["move"]:
            advice = "You played Stockfish's recommended move. Differences between searches can affect the grade."
        else:
            advice = f"Consider {moveAnalysis['bestMoveSan']}. {describeAlternative(previousBoard, bestMove)}"

    return {**moveAnalysis, **grade, "advice": advice}

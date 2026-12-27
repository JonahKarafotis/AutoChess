import chess
from autochess.core import board, reconciliation


def getPromotionChoices(gameBoard, startSquare, endSquare):
    # Only offer promotions that are legal in the current logical position.
    if not board.isValidSquare(startSquare) or not board.isValidSquare(endSquare):
        return []

    movePrefix = startSquare + endSquare
    legalMoves = [move.uci() for move in gameBoard.legal_moves]
    return [piece for piece in "qrbn" if movePrefix + piece in legalMoves]


def simulatePhysicalMove(physicalBoard, gameBoard, startSquare, endSquare, promotion=None):
    # Compound simulator moves must start from a synchronized placement.
    if reconciliation.compareBoards(physicalBoard, gameBoard):
        raise ValueError("Restore the physical board before moving another piece.")

    # Perform all physical changes on a temporary board. If an operation fails,
    # neither the measured placement nor the logical game state is changed.
    tempBoard = [row.copy() for row in physicalBoard]
    board.movePiece(tempBoard, startSquare, endSquare)

    promotionChoices = getPromotionChoices(gameBoard, startSquare, endSquare)
    if promotionChoices and promotion not in promotionChoices:
        raise ValueError("Choose a valid promotion piece: q, r, b, or n.")
    if not promotionChoices and promotion is not None:
        raise ValueError("Promotion is not available for this move.")

    move = chess.Move.from_uci(startSquare + endSquare + (promotion or ""))
    description = None

    # The logical board identifies special-move mechanics for the simulator.
    # Illegal attempts still produce the raw physical placement, which the
    # independent reconciliation step will reject. Never push onto gameBoard here.
    if move in gameBoard.legal_moves:
        if gameBoard.is_castling(move):
            rank = startSquare[1]

            if gameBoard.is_kingside_castling(move):
                rookStart, rookEnd = "h" + rank, "f" + rank
            else:
                rookStart, rookEnd = "a" + rank, "d" + rank

            board.movePiece(tempBoard, rookStart, rookEnd)
            description = f"Castling: moved the rook from {rookStart} to {rookEnd}."

        elif gameBoard.is_en_passant(move):
            capturedSquare = endSquare[0] + startSquare[1]
            board.removePiece(tempBoard, capturedSquare)
            description = f"En passant: removed the captured pawn from {capturedSquare}."

        elif move.promotion is not None:
            promotionPiece = promotion.upper() if gameBoard.turn == chess.WHITE else promotion
            board.placePiece(tempBoard, endSquare, promotionPiece)
            description = f"Promotion: replaced the pawn with {promotionPiece} on {endSquare}."

        elif gameBoard.is_capture(move):
            description = f"Capture: removed the piece on {endSquare}."

    # Publish the complete simulated placement as one transaction; the
    # controller still has to recognize and confirm it before committing.
    physicalBoard[:] = tempBoard
    return description

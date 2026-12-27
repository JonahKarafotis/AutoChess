import chess
from autochess.core import board


def compareBoards(physicalBoard, gameBoard):
    differences = []

    for y in range(8):
        for x in range(8):
            square = chess.square(x, 7 - y)
            piece = gameBoard.piece_at(square)

            expectedPiece = piece.symbol() if piece is not None else "."

            if physicalBoard[y][x] != expectedPiece:
                differences.append(chess.square_name(square))

    return differences


def getMismatchDetails(physicalBoard, gameBoard):
    details = []

    for square in compareBoards(physicalBoard, gameBoard):
        x, y = board.squareToCoordinates(square)
        actualPiece = physicalBoard[y][x]

        squareIndex = chess.parse_square(square)
        piece = gameBoard.piece_at(squareIndex)
        expectedPiece = piece.symbol() if piece is not None else "."

        details.append({
            "square": square,
            "expected": expectedPiece,
            "actual": actualPiece
        })

    return details


def restorePhysicalBoard(physicalBoard, gameBoard):
    # Synchronize the simulated placement without editing the logical board.
    for mismatch in getMismatchDetails(physicalBoard, gameBoard):
        square = mismatch["square"]
        expected = mismatch["expected"]
        if expected == ".":
            board.removePiece(physicalBoard, square)
        else:
            board.placePiece(physicalBoard, square, expected)


def detectMove(physicalBoard, gameBoard):
    matchingMoves = []

    for move in gameBoard.legal_moves:
        # Create a copy of gameBoard
        tempBoard = gameBoard.copy()
        # Execute the move on the copy
        tempBoard.push(move)
        # Compare the temporary board against physicalBoard
        if compareBoards(physicalBoard, tempBoard) == []:
            # If they match, append move to matchingMoves
            matchingMoves.append(move)
    
    # Return the move if exactly one match exists
    if len(matchingMoves) == 1:
        return matchingMoves[0]
    # Otherwise return None
    return None

if __name__ == "__main__":
    physicalBoard = board.createBoard()
    board.setupBoard(physicalBoard)
    gameBoard = chess.Board()

    print("Initial differences:", compareBoards(physicalBoard, gameBoard))

    board.movePiece(physicalBoard, "e2", "e4")
    print("Differences after physical move:", compareBoards(physicalBoard, gameBoard))
    print("Mismatch details:", getMismatchDetails(physicalBoard, gameBoard))

    gameBoard.push_uci("e2e4")
    print("Differences after logical move:", compareBoards(physicalBoard, gameBoard))

    physicalBoard = board.createBoard()
    board.setupBoard(physicalBoard)
    gameBoard = chess.Board()

    board.movePiece(physicalBoard, "e2", "e4")

    detectedMove = detectMove(physicalBoard, gameBoard)

    print("Detected move:", detectedMove)

    if detectedMove is not None:
        gameBoard.push(detectedMove)
        print("Move committed:", detectedMove)
    else:
        print("No matching legal move detected.")

    print("Remaining differences:", compareBoards(physicalBoard, gameBoard))

def createBoard():
    # Chessboard setup
    board = []

    # Create an empty 8x8 chessboard
    for i in range(8):
        row = []

        for j in range(8):
            row.append(".")

        board.append(row)

    return board

def setupBoard(board):
    board[0] = ["r", "n", "b", "q", "k", "b", "n", "r"]
    board[1] = ["p", "p", "p", "p", "p", "p", "p", "p"]
    board[6] = ["P", "P", "P", "P", "P", "P", "P", "P"]
    board[7] = ["R", "N", "B", "Q", "K", "B", "N", "R"]

def displayBoard(board):
    for row in board:
        print(" ".join(row))

def squareToCoordinates(square):
    x = "abcdefgh".index(square[0])
    y = 8 - int(square[1])

    return x, y

def movePiece(board, startSquare, endSquare):
    # Validate the movement before changing any physical squares.
    if not isValidSquare(startSquare):
        raise ValueError("Invalid starting square. Enter a square from a1 to h8.")

    if not isValidSquare(endSquare):
        raise ValueError("Invalid destination square. Enter a square from a1 to h8.")

    if startSquare == endSquare:
        raise ValueError("Starting and destination squares must be different.")

    x1, y1 = squareToCoordinates(startSquare)
    x2, y2 = squareToCoordinates(endSquare)

    if board[y1][x1] == ".":
        raise ValueError("The starting square is empty.")

    board[y2][x2] = board[y1][x1]
    board[y1][x1] = "."

def isValidSquare(square):
    return len(square) == 2 and square[0] in "abcdefgh" and square[1] in "12345678"


def placePiece(board, square, piece):
    # Validate the square and piece before modifying the board.
    if not isinstance(square, str) or not isValidSquare(square):
        raise ValueError("Invalid square. Enter a square from a1 to h8.")

    if not isinstance(piece, str) or len(piece) != 1 or piece not in "PNBRQKpnbrqk":
        raise ValueError("Invalid piece. Enter a single valid chess piece symbol.")

    x, y = squareToCoordinates(square)
    board[y][x] = piece


def removePiece(board, square):
    # Validate the square before clearing it.
    if not isinstance(square, str) or not isValidSquare(square):
        raise ValueError("Invalid square. Enter a square from a1 to h8.")

    x, y = squareToCoordinates(square)
    board[y][x] = "."


if __name__ == "__main__":
    board = createBoard()
    setupBoard(board)
    displayBoard(board)

    while True:
        startSquare = input("Enter starting square: ").strip().lower()

        if startSquare == "quit":
            break

        endSquare = input("Enter destination square: ").strip().lower()

        try:
            movePiece(board, startSquare, endSquare)
        except ValueError as error:
            print(error)
            continue

        displayBoard(board)

    print("Game ended.")

"""Offline tactical puzzle training using the existing physical-board simulator."""

import csv
import json
import random
import tempfile
from dataclasses import dataclass
from pathlib import Path

import chess
from autochess.ai import coach
from autochess.core import board, reconciliation, simulation
from autochess.paths import DATA_DIRECTORY


PUZZLES_PATH = DATA_DIRECTORY / "puzzles.csv"
STARTER_PATH = DATA_DIRECTORY / "starter_puzzles.csv"
PROGRESS_PATH = DATA_DIRECTORY / "puzzle_progress.json"
PUZZLE_FIELDS = ("PuzzleId", "FEN", "Moves", "Rating", "Themes", "Difficulty", "Source")
DIFFICULTIES = ("beginner", "intermediate", "advanced", "expert")
THEMES = {
    "mateIn1": "Mate in one", "mateIn2": "Mate in two", "mateIn3": "Mate in three",
    "fork": "Fork", "pin": "Pin", "skewer": "Skewer", "sacrifice": "Sacrifice",
    "discoveredAttack": "Discovered attack", "promotion": "Promotion",
    "deflection": "Deflection", "hangingPiece": "Hanging piece", "backRankMate": "Back-rank mate"
}


def difficultyForRating(rating):
    if rating < 1200:
        return "beginner"
    if rating < 1600:
        return "intermediate"
    if rating < 2000:
        return "advanced"
    return "expert"


@dataclass(frozen=True)
class Puzzle:
    puzzleId: str
    fen: str
    moves: tuple
    rating: int | None
    themes: tuple
    difficulty: str
    source: str

    def startingBoard(self):
        # Lichess FEN is BEFORE the opponent's setup move. The player begins
        # after applying the first UCI move, not at the raw FEN position.
        gameBoard = chess.Board(self.fen)
        gameBoard.push(self.moves[0])
        return gameBoard


def parsePuzzle(row):
    puzzleId = row["PuzzleId"].strip()
    if not puzzleId:
        raise ValueError("A puzzle must have an ID.")

    rating = int(row["Rating"]) if row["Rating"].strip() else None
    if rating is not None and rating < 0:
        raise ValueError("Puzzle rating must be nonnegative.")
    difficulty = row["Difficulty"].strip().lower()
    if difficulty not in DIFFICULTIES:
        raise ValueError("Unknown puzzle difficulty.")

    fen = row["FEN"].strip()
    gameBoard = chess.Board(fen)
    if not gameBoard.is_valid():
        raise ValueError("Invalid puzzle starting position.")

    moves = tuple(chess.Move.from_uci(move) for move in row["Moves"].split())
    # Setup move, player solution, optional alternating reply / solution pairs.
    if len(moves) < 2 or len(moves) % 2 != 0:
        raise ValueError("Puzzle must contain a setup move and end on a player's move.")
    for move in moves:
        if gameBoard.is_game_over(claim_draw=False) or move not in gameBoard.legal_moves:
            raise ValueError(f"Illegal move in puzzle {puzzleId}: {move.uci()}")
        gameBoard.push(move)

    themes = tuple(row["Themes"].split())
    return Puzzle(puzzleId, fen, moves, rating, themes, difficulty, row["Source"].strip())


def loadPuzzles(path=None):
    if path is None:
        path = PUZZLES_PATH if PUZZLES_PATH.is_file() else STARTER_PATH
    collection = []
    ids = set()
    with Path(path).open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not set(PUZZLE_FIELDS).issubset(reader.fieldnames or ()):
            raise ValueError("The puzzle CSV is missing required columns. Run import_puzzles.py first.")
        for line, row in enumerate(reader, start=2):
            try:
                puzzle = parsePuzzle(row)
                if puzzle.puzzleId in ids:
                    raise ValueError("Duplicate puzzle ID.")
            except (ValueError, KeyError, AttributeError, TypeError) as error:
                raise ValueError(f"Invalid puzzle CSV row {line}: {error}") from error
            ids.add(puzzle.puzzleId)
            collection.append(puzzle)
    return collection


def filterPuzzles(collection, difficulty=None, theme=None):
    return [puzzle for puzzle in collection
            if (difficulty is None or puzzle.difficulty == difficulty)
            and (theme is None or theme in puzzle.themes)]


def loadProgress(path=PROGRESS_PATH):
    try:
        with Path(path).open(encoding="utf-8") as file:
            progress = json.load(file)
    except FileNotFoundError:
        return {}
    if not isinstance(progress, dict):
        raise ValueError("Invalid puzzle progress file.")
    for puzzleId, record in progress.items():
        if not isinstance(record, dict) or any(type(record.get(key)) is not int or record[key] < 0
                                               for key in ("attempts", "solved", "wrongMoves", "hints")):
            raise ValueError(f"Invalid progress record for puzzle {puzzleId}.")
        if record["solved"] > record["attempts"]:
            raise ValueError(f"Invalid solved count for puzzle {puzzleId}.")
    return progress


def saveProgress(progress, path=PROGRESS_PATH):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tempPath = None
    try:
        # Write the complete JSON first, then replace the previous file.
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         delete=False, suffix=".tmp") as file:
            tempPath = Path(file.name)
            json.dump(progress, file, indent=2)
            file.write("\n")
        tempPath.replace(path)
    finally:
        if tempPath is not None and tempPath.exists():
            tempPath.unlink()


def recordAttempt(progress, puzzleId, result):
    record = progress.setdefault(puzzleId, {"attempts": 0, "solved": 0, "wrongMoves": 0, "hints": 0})
    record["attempts"] += 1
    record["solved"] += int(result["solved"])
    record["wrongMoves"] += result["wrongMoves"]
    record["hints"] += result["hints"]


def selectPuzzle(collection, progress):
    if not collection:
        return None
    # Prefer unsolved positions, but allow practice of previously solved ones.
    unsolved = [puzzle for puzzle in collection if not progress.get(puzzle.puzzleId, {}).get("solved", 0)]
    return random.choice(unsolved or collection)


def displayPuzzleBoard(physicalBoard, gameBoard):
    print("\nPhysical board:")
    board.displayBoard(physicalBoard)
    print("\nLogical game board:")
    print(gameBoard)
    print("Remaining differences:", reconciliation.compareBoards(physicalBoard, gameBoard))


def simulateMove(physicalBoard, gameBoard, move):
    uci = move.uci()
    description = simulation.simulatePhysicalMove(physicalBoard, gameBoard, uci[:2], uci[2:4], uci[4:] or None)
    if description is not None:
        print(description)
    return reconciliation.detectMove(physicalBoard, gameBoard)


def isCorrectMove(gameBoard, detectedMove, expectedMove):
    if detectedMove is None or detectedMove not in gameBoard.legal_moves:
        return False
    if detectedMove == expectedMove:
        return True

    # More than one move can deliver immediate checkmate in a mate puzzle.
    # An actual legal checkmate is always a successful solution.
    candidate = gameBoard.copy()
    candidate.push(detectedMove)
    return candidate.is_checkmate()


def runPuzzle(puzzle):
    gameBoard = puzzle.startingBoard()
    physicalBoard = board.createBoard()
    reconciliation.restorePhysicalBoard(physicalBoard, gameBoard)
    index = 1
    wrongMoves = 0
    hints = 0
    stepHints = 0

    print(f"\nPuzzle {puzzle.puzzleId} | {puzzle.difficulty.title()}")
    if puzzle.rating is not None:
        print("Puzzle rating:", puzzle.rating)
    # Do not reveal the tactical pattern unless the selected filter implies it.
    print("Find the best move. Your opponent's replies follow the stored solution.")
    displayPuzzleBoard(physicalBoard, gameBoard)

    def result(action):
        return ({"solved": action == "solved", "action": action,
                 "wrongMoves": wrongMoves, "hints": hints}, physicalBoard, gameBoard)

    while True:
        expected = puzzle.moves[index]
        print("\nYour turn:", "White" if gameBoard.turn == chess.WHITE else "Black")
        startSquare = input("Enter starting square (or hint/skip/quit): ").strip().lower()
        if startSquare in ("skip", "quit"):
            return result(startSquare)
        if startSquare == "hint":
            hints += 1
            stepHints += 1
            if stepHints == 1:
                print("Hint: move the piece on", chess.square_name(expected.from_square))
            else:
                explanation = coach.describeAlternative(gameBoard, expected, "This is the stored puzzle solution.")
                print(f"Hint: {gameBoard.san(expected)} ({expected.uci()}). {explanation}")
            continue
        if not board.isValidSquare(startSquare):
            print("Invalid starting square. Enter a square from a1 to h8.")
            continue

        endSquare = input("Enter destination square: ").strip().lower()
        if endSquare in ("skip", "quit"):
            return result(endSquare)
        promotion = None
        choices = simulation.getPromotionChoices(gameBoard, startSquare, endSquare)
        if choices:
            while True:
                promotion = input("Promote to q, r, b, or n [q] (or cancel): ").strip().lower() or "q"
                if promotion == "cancel" or promotion in choices:
                    break
                print("Invalid promotion choice.")
            if promotion == "cancel":
                continue

        try:
            description = simulation.simulatePhysicalMove(physicalBoard, gameBoard, startSquare, endSquare, promotion)
        except ValueError as error:
            print(error)
            continue
        if description is not None:
            print(description)

        detected = reconciliation.detectMove(physicalBoard, gameBoard)
        if not isCorrectMove(gameBoard, detected, expected):
            wrongMoves += 1
            print("Incorrect solution. Restoring the board; try again or request a hint.")
            reconciliation.restorePhysicalBoard(physicalBoard, gameBoard)
            displayPuzzleBoard(physicalBoard, gameBoard)
            continue

        notation = gameBoard.san(detected)
        gameBoard.push(detected)
        print("Correct move:", notation)
        index += 1
        if gameBoard.is_checkmate() or index == len(puzzle.moves):
            print("Puzzle solved!")
            displayPuzzleBoard(physicalBoard, gameBoard)
            return result("solved")

        # Automatically simulate the known opponent reply, then ask for the
        # next player move in the puzzle. No Stockfish process is required.
        reply = puzzle.moves[index]
        replySan = gameBoard.san(reply)
        if simulateMove(physicalBoard, gameBoard, reply) != reply:
            reconciliation.restorePhysicalBoard(physicalBoard, gameBoard)
            raise RuntimeError("The simulated opponent reply did not reconcile.")
        gameBoard.push(reply)
        print(f"Opponent reply: {replySan} ({reply.uci()})")
        index += 1
        stepHints = 0
        displayPuzzleBoard(physicalBoard, gameBoard)


def chooseFilter(title, options):
    while True:
        print(f"\n{title}")
        print("1. Any (default)")
        for number, (_, label) in enumerate(options, start=2):
            print(f"{number}. {label}")
        print("0. Return to main menu")
        choice = input("Select [1]: ").strip().lower() or "1"
        if choice in ("0", "quit", "back"):
            return False, None
        if choice == "1":
            return True, None
        if choice.isdecimal() and 2 <= int(choice) <= len(options) + 1:
            return True, options[int(choice) - 2][0]
        print("Invalid selection.")


def runTrainer(puzzlePath=None, progressPath=PROGRESS_PATH):
    try:
        collection = loadPuzzles(puzzlePath)
        progress = loadProgress(progressPath)
    except (OSError, ValueError) as error:
        print("Unable to load puzzle training:", error)
        return
    if not collection:
        print("No puzzles available. Run python import_puzzles.py to install a collection.")
        return

    print("\nTactical puzzles")
    if puzzlePath is None and not PUZZLES_PATH.is_file():
        print("Using the small starter collection. Run python import_puzzles.py for the larger collection.")
    solved = sum(bool(progress.get(puzzle.puzzleId, {}).get("solved", 0)) for puzzle in collection)
    print(f"Available: {len(collection)} | Unique puzzles solved: {solved}")

    available = [(name, name.title()) for name in DIFFICULTIES if filterPuzzles(collection, difficulty=name)]
    selected, difficulty = chooseFilter("Choose puzzle difficulty:", available)
    if not selected:
        return
    remaining = filterPuzzles(collection, difficulty=difficulty)
    available = [(theme, label) for theme, label in THEMES.items() if filterPuzzles(remaining, theme=theme)]
    selected, theme = chooseFilter("Choose tactical theme:", available)
    if not selected:
        return
    remaining = filterPuzzles(remaining, theme=theme)

    while remaining:
        puzzle = selectPuzzle(remaining, progress)
        remaining.remove(puzzle)  # Do not repeat puzzles in one training session.
        try:
            result, _, _ = runPuzzle(puzzle)
        except (ValueError, RuntimeError) as error:
            print("Unable to complete puzzle:", error)
            return
        recordAttempt(progress, puzzle.puzzleId, result)
        try:
            saveProgress(progress, progressPath)
        except OSError as error:
            print("Unable to save puzzle progress:", error)

        if result["action"] == "quit":
            return
        print(f"Attempt: {result['wrongMoves']} incorrect moves, {result['hints']} hints.")
        if remaining:
            while True:
                choice = input("Press Enter for another puzzle or quit to return: ").strip().lower()
                if choice in ("quit", "back"):
                    return
                if not choice:
                    break
                print("Invalid selection.")
    print("No more puzzles match this training session's filters.")

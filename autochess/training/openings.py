"""Search a local chess opening catalogue and practice its recorded lines."""

import csv
import hashlib
import json
import re
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import chess
from autochess.ai import coach
from autochess.core import board, reconciliation, simulation
from autochess.paths import DATA_DIRECTORY
from autochess.storage import game_history


OPENINGS_PATH = DATA_DIRECTORY / "openings.tsv"
STARTER_PATH = DATA_DIRECTORY / "starter_openings.tsv"
PROGRESS_PATH = DATA_DIRECTORY / "opening_progress.json"
OPENING_FIELDS = ("eco", "name", "pgn")
PAGE_SIZE = 12


@dataclass(frozen=True)
class Opening:
    eco: str
    name: str
    moves: tuple
    pgn: str

    @property
    def openingId(self):
        # Different move orders with the same name remain separate lines.
        key = "\n".join([self.eco, self.name, " ".join(move.uci() for move in self.moves)])
        return hashlib.sha256(key.encode("utf-8")).hexdigest()


def parseOpening(row):
    eco = row["eco"].strip().upper()
    name = row["name"].strip()
    pgn = row["pgn"].strip()
    if not re.fullmatch(r"[A-E][0-9]{2}", eco) or not name or not pgn:
        raise ValueError("An opening requires a valid ECO code, name, and move sequence.")

    # Source TSV contains a single mainline of standard algebraic moves.
    # Parse each token explicitly so malformed moves cannot be silently skipped.
    tokens = re.sub(r"\b\d+\.(?:\.\.)?", " ", pgn).split()
    gameBoard = chess.Board()
    moves = []
    for token in tokens:
        if gameBoard.is_game_over(claim_draw=False):
            raise ValueError("Opening line continues after a completed game.")
        move = gameBoard.parse_san(token)
        if move not in gameBoard.legal_moves:
            raise ValueError(f"Illegal opening move: {token}")
        moves.append(move)
        gameBoard.push(move)
    if not moves:
        raise ValueError("An opening must contain at least one move.")
    return Opening(eco, name, tuple(moves), game_history.formatMoveHistory(gameBoard))


def readOpenings(file, label="opening TSV"):
    reader = csv.DictReader(file, delimiter="\t")
    if not set(OPENING_FIELDS).issubset(reader.fieldnames or ()):
        raise ValueError(f"{label} is missing eco, name or pgn columns.")
    results = []
    seen = set()
    for line, row in enumerate(reader, start=2):
        try:
            opening = parseOpening(row)
        except (ValueError, KeyError, AttributeError, TypeError) as error:
            raise ValueError(f"{label}, row {line}: {error}") from error
        if opening.openingId not in seen:
            results.append(opening)
            seen.add(opening.openingId)
    if not results:
        raise ValueError(f"{label} contains no openings.")
    return results


def loadOpenings(path=None):
    if path is None:
        path = OPENINGS_PATH if OPENINGS_PATH.is_file() else STARTER_PATH
    with Path(path).open(encoding="utf-8-sig", newline="") as file:
        return readOpenings(file, str(path))


def normalizeSearch(text):
    # Match case-insensitively, ignoring accents, apostrophes and punctuation.
    normalized = unicodedata.normalize("NFKD", text.casefold())
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    normalized = normalized.replace("'", "").replace("’", "")
    return " ".join(re.findall(r"[a-z0-9]+", normalized)).replace("defence", "defense")


def searchOpenings(collection, query):
    search = normalizeSearch(query)
    tokens = search.split()
    matches = []
    for opening in collection:
        name = normalizeSearch(opening.name)
        code = opening.eco.casefold()
        searchable = f"{name} {code}"
        if all(token in searchable for token in tokens):
            # Prioritize exact names/ECO codes and opening-family matches.
            rank = 0 if search in (name, code) else 1 if name.startswith(search) else 2 if search in name else 3
            matches.append((rank, name, len(opening.moves), opening.eco, opening.pgn, opening))
    matches.sort(key=lambda match: match[:-1])
    return [match[-1] for match in matches]


def progressKey(opening, side):
    return f"{opening.openingId}:{side}"


def loadProgress(path=PROGRESS_PATH):
    try:
        with Path(path).open(encoding="utf-8") as file:
            progress = json.load(file)
    except FileNotFoundError:
        return {}
    if not isinstance(progress, dict):
        raise ValueError("Invalid opening progress file.")
    for key, record in progress.items():
        counts = ("attempts", "guidedCompleted", "recallCompleted", "wrongMoves", "hints")
        if not isinstance(record, dict) or any(type(record.get(count)) is not int or record[count] < 0 for count in counts):
            raise ValueError(f"Invalid opening progress record: {key}")
        if record["guidedCompleted"] + record["recallCompleted"] > record["attempts"]:
            raise ValueError(f"Invalid completion counts: {key}")
    return progress


def saveProgress(progress, path=PROGRESS_PATH):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tempPath = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         delete=False, suffix=".tmp") as file:
            tempPath = Path(file.name)
            json.dump(progress, file, indent=2, ensure_ascii=False)
            file.write("\n")
        tempPath.replace(path)
    finally:
        if tempPath is not None and tempPath.exists():
            tempPath.unlink()


def recordAttempt(progress, opening, side, mode, result):
    key = progressKey(opening, side)
    record = progress.setdefault(key, {"name": opening.name, "eco": opening.eco,
                                       "side": side, "attempts": 0, "guidedCompleted": 0,
                                       "recallCompleted": 0, "wrongMoves": 0, "hints": 0})
    record["attempts"] += 1
    if result["completed"]:
        record["guidedCompleted" if mode == "guided" else "recallCompleted"] += 1
    record["wrongMoves"] += result["wrongMoves"]
    record["hints"] += result["hints"]


def selectOpening(collection):
    while True:
        query = input("\nSearch opening name or ECO code (Enter = browse all, quit = return): ").strip()
        if query.casefold() in ("quit", "back"):
            return None
        matches = searchOpenings(collection, query)
        if not matches:
            print("No matching openings. Try a shorter name or ECO code.")
            continue

        page = 0
        pages = (len(matches) + PAGE_SIZE - 1) // PAGE_SIZE
        while True:
            start = page * PAGE_SIZE
            end = min(start + PAGE_SIZE, len(matches))
            print(f"\n{len(matches)} matching opening lines | Page {page + 1}/{pages}")
            for number, opening in enumerate(matches[start:end], start=start + 1):
                print(f"{number}. {opening.eco} - {opening.name} ({len(opening.moves)} plies)")
            action = input("Select number, view <number>, next/previous, search, or quit: ").strip().casefold()
            if action in ("quit", "back"):
                return None
            if action in ("search", "s"):
                break
            if action in ("next", "n"):
                if page + 1 < pages:
                    page += 1
                else:
                    print("Already on the last page.")
                continue
            if action in ("previous", "prev", "p"):
                if page > 0:
                    page -= 1
                else:
                    print("Already on the first page.")
                continue
            parts = action.split()
            if len(parts) == 2 and parts[0] == "view" and parts[1].isdecimal() and 1 <= int(parts[1]) <= len(matches):
                opening = matches[int(parts[1]) - 1]
                print(f"{opening.eco} - {opening.name}: {opening.pgn}")
                continue
            if action.isdecimal() and 1 <= int(action) <= len(matches):
                return matches[int(action) - 1]
            print("Invalid selection.")


def displayTrainingBoard(physicalBoard, gameBoard):
    print("\nPhysical board:")
    board.displayBoard(physicalBoard)
    print("\nLogical game board:")
    print(gameBoard)
    print("Remaining differences:", reconciliation.compareBoards(physicalBoard, gameBoard))


def isPlayerTurn(gameBoard, side):
    return side == "both" or (side == "white" and gameBoard.turn == chess.WHITE) or (side == "black" and gameBoard.turn == chess.BLACK)


def supportsSide(opening, side):
    return side in ("white", "both") or (side == "black" and len(opening.moves) >= 2)


def runOpening(opening, side="white", mode="guided"):
    if side not in ("white", "black", "both") or mode not in ("guided", "recall"):
        raise ValueError("Choose white, black or both, and guided or recall mode.")
    if not supportsSide(opening, side):
        raise ValueError("This short opening line has no Black move to practice.")

    gameBoard = chess.Board()
    physicalBoard = board.createBoard()
    reconciliation.restorePhysicalBoard(physicalBoard, gameBoard)
    wrongMoves = 0
    hints = 0
    index = 0
    stepHints = 0

    print(f"\n{opening.eco} - {opening.name} | {side.title()} | {mode.title()}")
    print(f"Practice the {len(opening.moves)}-ply recorded line. Enter 'line' to view it.")
    displayTrainingBoard(physicalBoard, gameBoard)

    def result(completed):
        return ({"completed": completed, "wrongMoves": wrongMoves, "hints": hints}, physicalBoard, gameBoard)

    while index < len(opening.moves):
        expected = opening.moves[index]
        expectedSan = gameBoard.san(expected)
        if not isPlayerTurn(gameBoard, side):
            uci = expected.uci()
            description = simulation.simulatePhysicalMove(physicalBoard, gameBoard, uci[:2], uci[2:4], uci[4:] or None)
            if reconciliation.detectMove(physicalBoard, gameBoard) != expected:
                reconciliation.restorePhysicalBoard(physicalBoard, gameBoard)
                raise RuntimeError("The simulated opening reply did not reconcile.")
            gameBoard.push(expected)
            print(f"Opponent reply: {expectedSan} ({uci})")
            if description:
                print(description)
            index += 1
            stepHints = 0
            displayTrainingBoard(physicalBoard, gameBoard)
            continue

        print(f"\nMove {index + 1}/{len(opening.moves)} | Your turn: {'White' if gameBoard.turn else 'Black'}")
        if mode == "guided":
            explanation = coach.describeAlternative(gameBoard, expected, "This move is part of the selected opening line.")
            print(f"Play {expectedSan} ({expected.uci()}). {explanation}")
        start = input("Enter starting square (or hint/line/quit): ").strip().lower()
        if start in ("quit", "back"):
            return result(False)
        if start == "line":
            hints += 1
            print("Opening line:", opening.pgn)
            continue
        if start == "hint":
            hints += 1
            stepHints += 1
            if stepHints == 1:
                print("Hint: move the piece on", chess.square_name(expected.from_square))
            else:
                explanation = coach.describeAlternative(gameBoard, expected, "This move is part of the selected opening line.")
                print(f"Hint: {expectedSan} ({expected.uci()}). {explanation}")
            continue
        if not board.isValidSquare(start):
            print("Invalid starting square. Enter a square from a1 to h8.")
            continue
        end = input("Enter destination square: ").strip().lower()
        if end in ("quit", "back"):
            return result(False)
        promotion = None
        choices = simulation.getPromotionChoices(gameBoard, start, end)
        if choices:
            while True:
                promotion = input("Promote to q, r, b, or n [q] (or cancel): ").strip().lower() or "q"
                if promotion == "cancel" or promotion in choices:
                    break
                print("Invalid promotion choice.")
            if promotion == "cancel":
                continue

        try:
            description = simulation.simulatePhysicalMove(physicalBoard, gameBoard, start, end, promotion)
        except ValueError as error:
            print(error)
            continue
        if description:
            print(description)
        detected = reconciliation.detectMove(physicalBoard, gameBoard)
        if detected != expected:
            wrongMoves += 1
            if detected is None:
                print("No matching legal move detected. Restoring the board.")
            else:
                print(f"{gameBoard.san(detected)} is legal, but is outside this selected opening line. Try again.")
            reconciliation.restorePhysicalBoard(physicalBoard, gameBoard)
            displayTrainingBoard(physicalBoard, gameBoard)
            continue

        gameBoard.push(detected)
        print("Correct opening move:", expectedSan)
        index += 1
        stepHints = 0
        displayTrainingBoard(physicalBoard, gameBoard)

    print("Opening line completed!")
    print("Opening line:", opening.pgn)
    print(f"Attempt: {wrongMoves} deviations, {hints} hints/line reveals.")
    return result(True)


def chooseSide(opening):
    while True:
        side = input("Practice as white, black or both [white] (or back): ").strip().casefold() or "white"
        if side in ("back", "quit"):
            return None
        if side in ("white", "black", "both"):
            if supportsSide(opening, side):
                return side
            print("This short opening line contains no Black move. Choose White or both.")
        else:
            print("Choose white, black or both.")


def chooseMode():
    while True:
        mode = input("Training mode: guided or recall [guided] (or back): ").strip().casefold() or "guided"
        if mode in ("back", "quit"):
            return None
        if mode in ("guided", "recall"):
            return mode
        print("Choose guided (show each move) or recall (hints on demand).")


def runTrainer(openingPath=None, progressPath=PROGRESS_PATH):
    try:
        collection = loadOpenings(openingPath)
        progress = loadProgress(progressPath)
    except (OSError, ValueError) as error:
        print("Unable to load opening trainer:", error)
        return

    while True:
        completed = sum(any(progress.get(progressKey(opening, side), {}).get("guidedCompleted", 0)
                            or progress.get(progressKey(opening, side), {}).get("recallCompleted", 0)
                            for side in ("white", "black", "both")) for opening in collection)
        print(f"\nOpening practice | {len(collection):,} lines | {completed} practiced")
        if openingPath is None and not OPENINGS_PATH.is_file():
            print("Using the starter catalogue. Run python import_openings.py to install the full catalogue.")
        opening = selectOpening(collection)
        if opening is None:
            return
        side = chooseSide(opening)
        if side is None:
            continue
        mode = chooseMode()
        if mode is None:
            continue
        try:
            result, _, _ = runOpening(opening, side, mode)
        except (ValueError, RuntimeError) as error:
            print("Unable to complete opening practice:", error)
            return
        recordAttempt(progress, opening, side, mode, result)
        try:
            saveProgress(progress, progressPath)
        except OSError as error:
            print("Unable to save opening progress:", error)

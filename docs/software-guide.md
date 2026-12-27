# AutoChess software developer guide

This guide preserves the detailed, file-by-file learning notes. For quick setup, current features, and the project overview, start with the [repository README](../README.md).

AutoChess is a modular, offline smart chessboard and chess training project. The long-term goal is to build a physical board that recognizes chess pieces, guides moves using LEDs, and provides chess practice and AI coaching without an internet connection.

We are currently developing the **software simulator**. This lets us learn, test the chess logic, and establish the architecture before connecting sensors, LEDs, or a Raspberry Pi. The original system requirements and proposed hardware design are documented in [OpenBoard_System_Design_Specification.md](../OpenBoard_System_Design_Specification.md).

## 1. Overall software workflow

The most important design decision in AutoChess is that the **physical board and logical game board are separate**.

| Board | What it represents | Data structure |
| --- | --- | --- |
| Physical board | Where pieces are actually placed, including mistakes and incomplete moves. Currently simulated in Python. | An 8 x 8 list of lists of characters |
| Logical game board | The last accepted legal chess position, including whose turn it is, castling rights, en passant, and move history. | A `chess.Board` object from `python-chess` |

On the finished board, sensors will report the actual piece placements. They will not necessarily report a complete legal move. A player might lift a piece, put it on the wrong square, or accidentally disturb the board. The logical game state must not change until the physical placement matches an accepted legal move.

### Current simulated move cycle

```text
Physical movement (simulated today)
               |
               v
     Physical board placement
       [simulation.py + board.py]
               |
               v
      Compare / detect move <---- Current legal position
      [reconciliation.py]               [python-chess]
               |
               v
   Does exactly one legal move match?
       |                     |
      Yes                    No
       |                     |
       v                     v
 Confirm completion      Preserve logical state;
 and commit move         enter RECOVERY if mismatched
       |
       v
 Physical and logical boards synchronized
```

The comparison, candidate detection, and commitment are demonstrated in `autochess/core/reconciliation.py`. `autochess/ui/cli.py` now executes this cycle interactively, requiring explicit confirmation before committing a recognized move. The simulator rejects malformed square names, same-square movements, and movements from empty squares before changing any placement. A placement with no matching legal move, or an unconfirmed candidate, leaves the logical board unchanged. When discrepancies remain, the controller switches to recovery mode, where the user can automatically restore the simulated board or manually correct pieces until all 64 squares match the last committed legal position.

### Example: White plays e2 to e4

1. Both boards begin at the standard starting position.
2. `board.movePiece(physicalBoard, "e2", "e4")` changes only the simulated physical board.
3. `compareBoards()` finds two mismatches: `e4` and `e2`.
4. `detectMove()` generates all legal moves from the current logical board. It tests each move on an independent temporary copy.
5. The temporary board for `e2e4` matches the physical board exactly. The function returns that `chess.Move` object.
6. The demonstration commits that move with `gameBoard.push(detectedMove)`.
7. Comparing the boards again returns `[]`, meaning all piece placements match.

An invalid physical movement, such as `e2` to `e5` from the starting position, matches no legal move. The detector returns `None`, leaving the logical state unchanged.

## 2. Project structure

All implementation code now lives in the `autochess/` Python package, grouped by responsibility. Each subpackage has an `__init__.py` file; these are omitted from the tree for readability. The four root Python scripts are thin launchers, not duplicate implementations.

```text
AutoChess/
|-- main.py                 # Launch terminal application
|-- gui.py                  # Launch desktop application
|-- import_puzzles.py       # Launch puzzle importer
|-- import_openings.py      # Launch opening importer
|-- autochess/
|   |-- __init__.py
|   |-- paths.py            # Shared repository-relative paths
|   |-- core/
|   |   |-- board.py        # Simulated physical placement
|   |   |-- game.py         # Legal game state and outcomes
|   |   |-- simulation.py   # Complete move transactions
|   |   `-- reconciliation.py
|   |-- ai/
|   |   |-- engine.py       # Stockfish interface and analysis
|   |   `-- coach.py        # Move grading and coaching
|   |-- training/
|   |   |-- puzzles.py      # Tactical exercises and progress
|   |   `-- openings.py     # Opening search and practice
|   |-- storage/
|   |   `-- game_history.py # PGN export and move history
|   |-- ui/
|   |   |-- cli.py          # Terminal application controller
|   |   |-- desktop.py      # Tkinter window and chessboard
|   |   `-- session.py      # GUI-independent session rules
|   `-- importers/
|       |-- import_puzzles.py
|       `-- import_openings.py
|-- tests/                  # Automated tests, including test_project_layout.py
|-- data/                   # Starter files, local datasets and progress
|-- docs/                   # Software guide and GUI screenshot
|-- engines/                # Local Stockfish distribution (ignored)
|-- games/                  # Local PGN exports (ignored)
|-- .venv/                  # Local Python environment (ignored)
|-- requirements.txt
|-- .gitignore
|-- .gitattributes
|-- README.md
`-- OpenBoard_System_Design_Specification.md
```

| Folder | Responsibility |
| --- | --- |
| `autochess/core/` | Chess rules, simulated physical board, special moves and move reconciliation |
| `autochess/ai/` | Stockfish UCI lifecycle, position evaluations and coaching |
| `autochess/training/` | Tactical puzzles, opening practice and persistent attempts |
| `autochess/storage/` | Committed move history and PGN export (future: player profiles) |
| `autochess/ui/` | Desktop and terminal applications, plus session controller independent of Tkinter |
| `autochess/importers/` | Utilities that validate and import optional training datasets |
| `tests/` | Regression, GUI integration and package-layout checks |
| `data/` | Bundled starter datasets and locally imported data/progress |
| `docs/` | Detailed software guide and GUI screenshot |

Internal modules now import each other by explicit package paths, for example:

```python
from autochess.core import board, reconciliation
from autochess.ai import engine
from autochess.training import puzzles
```

`autochess/paths.py` locates the repository root independently of the current working directory and centralizes the data, engine and game directories. Existing datasets, Stockfish files and PGN saves remain in their original locations. No separate package installation or `PYTHONPATH` configuration is required for the root launchers.

The original design specification remains at the root as the historical project proposal. For function-by-function explanations, use the rest of this guide.

## 3. `autochess/core/board.py` — Physical board simulator

This file represents the physical playing surface. It deliberately does not enforce chess rules: just as a person can physically place a piece on an incorrect square, the simulator allows raw placement changes.

### Representation

The board is an 8 x 8 list of lists. Each element is a one-character string:

| Piece | White | Black |
| --- | --- | --- |
| Pawn | `P` | `p` |
| Knight | `N` | `n` |
| Bishop | `B` | `b` |
| Rook | `R` | `r` |
| Queen | `Q` | `q` |
| King | `K` | `k` |
| Empty square | `.` | `.` |

The array is displayed from White's perspective. The top row is rank 8 and the bottom row is rank 1.

```text
      x=0 1 2 3 4 5 6 7
         a b c d e f g h
y=0  8   r n b q k b n r
y=1  7   p p p p p p p p
y=2  6   . . . . . . . .
y=3  5   . . . . . . . .
y=4  4   . . . . . . . .
y=5  3   . . . . . . . .
y=6  2   P P P P P P P P
y=7  1   R N B Q K B N R
```

We access an individual square using `board[y][x]`: the row comes first, followed by the column.

### Functions

#### `createBoard()`

Creates an empty board using nested `for` loops. The outer loop creates eight independent rows, and the inner loop fills each row with eight `"."` values. Returns the completed list of lists.

```python
physicalBoard = createBoard()
```

#### `setupBoard(board)`

Places the white and black pieces in their starting positions by replacing rows 0, 1, 6, and 7. This modifies the provided list directly. It assumes the board was freshly created or its middle four rows are already empty; it is not a complete reset function for a used board.

```python
setupBoard(physicalBoard)
```

#### `displayBoard(board)`

Prints each row as a string using `" ".join(row)`. This is our current terminal-based display and is useful for debugging simulated piece locations.

#### `squareToCoordinates(square)`

Converts standard chess notation into our array's `(x, y)` coordinates:

```python
x = "abcdefgh".index(square[0])
y = 8 - int(square[1])
```

| Chess square | Returned `(x, y)` | Array access |
| --- | --- | --- |
| `a8` | `(0, 0)` | `board[0][0]` |
| `h8` | `(7, 0)` | `board[0][7]` |
| `e2` | `(4, 6)` | `board[6][4]` |
| `e4` | `(4, 4)` | `board[4][4]` |
| `a1` | `(0, 7)` | `board[7][0]` |

The subtraction is necessary because chess ranks increase from bottom to top while array row indices increase from top to bottom.

#### `movePiece(board, startSquare, endSquare)`

Converts both squares to array coordinates, copies the piece from its origin to the destination, and replaces the origin with `"."`. For example:

```python
movePiece(physicalBoard, "e2", "e4")
```

This function modifies only the simulated physical board. Before modifying either square, it calls `isValidSquare()` for both inputs, rejects identical starting and destination squares, and checks that the starting square contains a piece. Invalid movements raise `ValueError` with an explanatory message, leaving the board unchanged. Both terminal loops catch this exception and request a new movement.

The function still does not check turns or chess legality. It overwrites the destination (which can simulate an ordinary capture) and does not implement special-move placement sequences by itself. The `placePiece()` function can restore an overwritten piece through the controller's interactive recovery mode.

#### `isValidSquare(square)`

Returns `True` only for a two-character chess square with a lowercase file `a` through `h` and rank `1` through `8`. It checks the string length first so short-circuit evaluation prevents indexing an empty or incomplete string. The terminal controllers normalize user input using `.strip().lower()` before calling the simulator, so uppercase and surrounding whitespace are accepted at the prompts.

#### `placePiece(board, square, piece)`

Places a specified chess piece on an individual physical square. It validates the square and requires a single piece symbol from `PNBRQKpnbrqk` before calling `squareToCoordinates()` and assigning the piece to `board[y][x]`. Invalid inputs raise `ValueError` before any board modification. Uppercase piece symbols represent white pieces, so their case must be preserved. This function deliberately allows replacing an occupied square, which is useful for correcting placement errors and setting up exercises.

```python
placePiece(physicalBoard, "e4", "P")
```

#### `removePiece(board, square)`

Validates the square, translates it into array coordinates, and sets `board[y][x]` to `"."`. Removing an already empty square is safe. Like `placePiece()`, it changes only the physical board and never modifies or validates the logical chess position.

```python
removePiece(physicalBoard, "e4")
```

These functions provide the physical editing operations used by the interactive recovery commands in `autochess/ui/cli.py` and the compound-move simulator in `autochess/core/simulation.py`.

### Standalone demonstration

Run `python -m autochess.core.board` to enter starting and destination squares repeatedly and see the physical placement change. Enter `quit` at the starting-square prompt to exit. It is a raw simulator, not a legal chess game.

## 4. `autochess/core/game.py` - Logical chess moves and game outcomes

This module demonstrates using the installed `python-chess` library to enforce chess rules. Rather than implementing every rule ourselves, we let the library manage the authoritative legal game state.

### The logical board

```python
import chess

gameBoard = chess.Board()
```

Unlike the physical board's list of characters, a `chess.Board` also tracks the active player, move history, castling rights, en passant availability, and move counters. The library can determine legal moves, checks, checkmate, and draw conditions. The application now detects automatic game endings and supports explicitly claimed draws under the initial current-position policy described below.

### `playMove(gameBoard, startSquare, endSquare)`

This function accepts a requested move in two parts, combines them into UCI notation (for example, `"e2" + "e4"` becomes `"e2e4"`), then creates a move object using `chess.Move.from_uci()`.

It first rejects a move if the game has already ended automatically. It then checks membership in `gameBoard.legal_moves` before calling `gameBoard.push(move)`. This is important because `push()` itself is not a legality or game-completion check.

| Return value | Meaning |
| --- | --- |
| `True` | The move was legal and committed. |
| `False` | The validly formatted move was illegal or the game already ended automatically; the board was not changed. |

```python
print(playMove(gameBoard, "e2", "e5"))  # False
print(playMove(gameBoard, "e2", "e4"))  # True
print(playMove(gameBoard, "e7", "e5"))  # True
```

The helper currently assumes well-formed UCI input and does not provide a dedicated promotion interface or catch malformed-input exceptions. It is useful for directly requested moves, whereas physical move recognition uses the separate reconciliation algorithm.

### `getGameOutcome(gameBoard)`

Checks the last committed logical position using `gameBoard.outcome(claim_draw=False)`. It returns `None` if the game is still active; otherwise, it returns a dictionary containing the winner (`"White"`, `"Black"`, or `None` for a draw), the termination reason, and the standard result string (`1-0`, `0-1`, or `1/2-1/2`). For example:

```python
{"winner": "Black", "reason": "CHECKMATE", "result": "0-1"}
```

Automatic game endings include checkmate, stalemate, insufficient material as recognized by `python-chess`, fivefold repetition, and the 75-move rule. Checking these conditions does not modify the logical position or history. Setting `claim_draw=False` prevents claimable draws from ending a game without the player's choice.

### `getClaimableDraw(gameBoard)`

Returns a draw-outcome dictionary when the current committed position already satisfies the 50-move rule (`gameBoard.is_fifty_moves()`) or threefold repetition (`gameBoard.is_repetition(3)`), or `None` when neither is available. Automatic game endings take precedence. When both claimable conditions are satisfied, the function reports the 50-move rule first.

This initial policy does **not** support prospective claims based on a proposed but unplayed move. A later tournament-oriented implementation could ask the player to specify and validate that intended move. Repetition detection relies on actual move history, not solely on piece placement or a standalone FEN. The claim does not push a move or modify the board's history.

### Standalone demonstration

Run `python -m autochess.core.game`. The three Boolean results above are printed, followed by the board after the two accepted moves.

## 5. `autochess/core/reconciliation.py` — Compare and recognize moves

This is the bridge between the physical board and the logical chess state. It answers two questions:

1. Which squares disagree between the two boards?
2. Does the current physical placement match the result of exactly one legal move?

### `compareBoards(physicalBoard, gameBoard)`

Returns a list of chess square names where the actual and expected pieces differ.

The function loops through all 64 squares. For each physical array coordinate, it obtains the corresponding logical square with:

```python
square = chess.square(x, 7 - y)
piece = gameBoard.piece_at(square)
expectedPiece = piece.symbol() if piece is not None else "."
```

`chess.square()` uses a zero-based file and rank starting at a1, so `7 - y` converts our top-down row index into its bottom-up rank index. `piece_at()` returns a piece object or `None`; the piece symbol (or `"."` for empty) can then be compared to the physical array value.

If a mismatch exists, `chess.square_name(square)` converts the logical square index into a name such as `"e4"`, which is appended to the result list.

Examples:

| Physical board state | Returned differences |
| --- | --- |
| Matches logical board | `[]` |
| Pawn moved from e2 to e4; logical board unchanged | `['e4', 'e2']` |

Differences are returned in the physical array's top-to-bottom, left-to-right traversal order. An empty list confirms matching **piece placements**, not that additional chess metadata could be inferred from the physical board.

### `getMismatchDetails(physicalBoard, gameBoard)`

Builds on `compareBoards()` to report the expected and actual piece on each mismatched square. It iterates over the square names returned by the comparison, converts each name to physical array coordinates using `board.squareToCoordinates()`, and retrieves the corresponding logical piece using `chess.parse_square()` and `gameBoard.piece_at()`.

It returns a list of dictionaries, one per discrepancy. For example, if the physical white pawn moves from e2 to e4 while the logical game remains at its starting position:

```python
[
    {"square": "e4", "expected": ".", "actual": "P"},
    {"square": "e2", "expected": "P", "actual": "."}
]
```

The function does not modify either board. It returns an empty list if the positions match, and uses the same ordering as `compareBoards()`. The controller uses these dictionaries to display concise correction information. A future LED or touchscreen adapter can use the same structured data without parsing terminal text.

### `detectMove(physicalBoard, gameBoard)`

Identifies a move from piece placement alone, without needing the user to provide an origin or destination to the detection function.

The algorithm:

1. Create an empty `matchingMoves` list.
2. Iterate through `gameBoard.legal_moves`.
3. Create a temporary copy of `gameBoard` using `gameBoard.copy()`.
4. Apply the candidate move to that copy with `tempBoard.push(move)`.
5. Use `compareBoards(physicalBoard, tempBoard)` to see whether every square matches.
6. Append any matching candidate to `matchingMoves`.
7. Return the matching `chess.Move` only if there is exactly one; otherwise, return `None`.

The copies are essential. Testing candidate moves must not change which player's turn it is or alter the real move history. The original logical board is only updated later, when the selected move is accepted and committed.

Because this approach examines the complete board, it can recognize the final placement of standard captures, castling, en passant, and all four promotion types. The simulator now provides complete placements for these moves through `autochess/core/simulation.py`. A reliable live-sensor completion policy for intermediate moves such as rook-first castling is still needed.

`None` means no unique matching move was found. This can happen when the board is unchanged, a move is incomplete, a placement is illegal, or multiple candidates match. The controller distinguishes an unchanged or restored placement from a mismatch and enters recovery if differences remain. A more sophisticated policy for incomplete multi-step moves is still needed.

### Move commitment and standalone demonstration

The guarded test section in this file demonstrates both comparison and recognition. After detecting a move, it commits the returned candidate directly using `gameBoard.push(detectedMove)`, then compares the boards again. The separate `playMove()` helper is not used in this demonstration because the candidate has already been generated from the logical board's legal moves.

Run `python -m autochess.core.reconciliation` to see:

```text
Initial differences: []
Differences after physical move: ['e4', 'e2']
Mismatch details: [{'square': 'e4', 'expected': '.', 'actual': 'P'}, {'square': 'e2', 'expected': 'P', 'actual': '.'}]
Differences after logical move: []
Detected move: e2e4
Move committed: e2e4
Remaining differences: []
```

## 6. `autochess/core/simulation.py` - Special-move simulator

This module lets the terminal user request an entire simulated chess move using the normal starting-square and destination-square prompts. It is deliberately separate from `autochess/core/board.py`, whose functions remain raw physical placement operations, and from `autochess/core/reconciliation.py`, which identifies a completed move from the measured placement alone.

### `getPromotionChoices(gameBoard, startSquare, endSquare)`

Returns the legal promotion choices for the specified origin and destination. It compares the requested square pair against legal UCI moves with `q`, `r`, `b`, or `n` appended. It returns an empty list for an ordinary move or an illegal promotion attempt. This lets the controller prompt for a replacement piece only when a promotion is available.

### `simulatePhysicalMove(physicalBoard, gameBoard, startSquare, endSquare, promotion=None)`

Requires the physical placement to match the logical board at the start. It copies the physical list of lists and uses `board.movePiece()` to simulate the movement on that temporary placement. It then uses `python-chess` to identify the additional placements required for a legal special move:

| Move | Physical simulation |
| --- | --- |
| Ordinary move or capture | Move the piece to the destination; any captured piece is overwritten. |
| Kingside castling | Move the king and then the rook from h1/h8 to f1/f8. |
| Queenside castling | Move the king and then the rook from a1/a8 to d1/d8. |
| En passant | Move the capturing pawn and remove the captured pawn from its separate square. |
| Promotion (including a capture) | Move the pawn, then replace it with the selected queen, rook, bishop, or knight, preserving color. |

Only a legal special-move candidate triggers those extra operations. An illegal move with valid square inputs can still produce a raw incorrect physical placement; the reconciliation and recovery workflow remains responsible for rejecting and correcting it. Invalid promotion input raises `ValueError` without changing the original physical placement. After all operations succeed, the function publishes the temporary placement and returns an optional description for the terminal.

The function **never commits a logical move**. The controller independently calls `detectMove()` on the resulting placement, displays the detected move, and requests confirmation before updating `gameBoard`. The special-move helper is a simulator convenience; future physical sensors must report actual piece locations and must not assume that every requested special move was completed correctly.

## 7. `autochess/ui/cli.py` - Central application

This is the application entry point and interactive game controller. Its current responsibilities are:

- Import the physical board, engine, game, reconciliation, simulation, and chess modules.
- Offer a choice of human-versus-Stockfish or two-player gameplay, including the difficulty preset and human's color in Stockfish mode.
- Launch the tactical puzzle trainer as a separate training mode, then return to the main menu.
- Launch the searchable opening practice trainer as a separate training mode.
- Create an independent `gameBoard` with `chess.Board()` and initialize `physicalBoard` using `board.createBoard()` and `restorePhysicalBoard()`.
- Print both starting positions to the terminal.
- Display the active player and request a starting and destination square in a continuous loop.
- Ask for a promotion piece when the requested move is a legal promotion.
- Simulate the complete physical movement using `simulation.simulatePhysicalMove()` without modifying the logical board.
- Catch `ValueError` from invalid physical movement inputs and restart the loop without modifying the logical or physical placement.
- Identify a unique legal candidate using `reconciliation.detectMove()`.
- Ask the user for confirmation before committing the detected move with `gameBoard.push()`.
- Display committed move history on request and when a session ends; export that history as a PGN file for later review.
- On a computer turn, request a single engine reply, guide physical execution, and commit only if the detected move is the selected engine reply.
- Distinguish a physical placement that matches the unchanged logical board from an invalid or incomplete placement.
- Display the physical board and remaining mismatched squares, including each square's expected and detected piece, after each attempt.
- Switch to recovery mode when unresolved discrepancies remain; resume normal play only when all squares match again.
- Offer automatic simulated restoration or manual correction in recovery mode.
- Detect automatic game endings before requesting another move, and announce the result.
- Allow the active player to explicitly claim an available draw.
- Exit when the user enters `quit` at the starting-square or recovery prompt, or selects recovery option 3.

Run `python main.py` to select a game mode and begin moving pieces. The interactive loop lives inside `runGame(gameBoard=None, stockfish=None, humanColor=chess.WHITE, thinkTime=0.5)`. With no arguments, this function starts a standard two-player game; automated tests can pass a prepared legal `chess.Board` and a mock engine to exercise specific positions and computer replies. The `main()` function displays the game-mode menu and starts and stops a real Stockfish process only when the player chooses the computer opponent. The game loop returns the final physical and logical boards when the session ends or the user quits. `autochess/ui/cli.py` uses the outcome helpers in `autochess/core/game.py` but does not call `game.playMove()` because the detected candidate is already a move from the logical board's legal-move list.

### Play against Stockfish

The launch menu is:

```text
AutoChess
1. Play against Stockfish (default)
2. Two-player game
3. Tactical puzzles
4. Opening practice
5. Quit
Select a game mode [1]:
```

Select option 1 (or Enter), choose a difficulty (Casual is the default), then choose White or Black. White moves first, so Stockfish immediately selects a move if the human chooses Black. The `main()` function starts Stockfish once, configures the selected strength, and uses a `finally` block to stop it when the game ends or an exception occurs. Selecting option 2 does not require Stockfish.

The human enters starting and destination squares and confirms a recognized move as before. On each computer turn, `engine.getEngineMove()` requests a legal reply from the committed game position. The controller stores this reply in `pendingEngineMove` and displays both its algebraic notation and UCI representation, for example:

```text
Turn: Black
Stockfish is thinking...
Stockfish selected: e5 (e7e5)
Press Enter to simulate, enter a UCI move, history/analyze/review/coach, or quit:
```

Pressing Enter explicitly requests the complete simulated physical move. Alternatively, enter a UCI movement such as `e7e5` to simulate executing the displayed instruction manually. Special moves use the same compound simulator mechanics, including promotion suffixes such as `a7a8q`. The controller calls `reconciliation.detectMove()` on the resulting placement and commits only if the detected move exactly matches `pendingEngineMove`. Choosing a different legal move is not sufficient. An incorrect placement triggers recovery to the last committed position, and the same pending reply is offered again without asking Stockfish for a replacement. Entering `quit` before physical execution does not commit the pending reply.

This models the future board's guided opponent moves, but automatic execution via Enter is a simulator convenience, not mechanical piece movement. Stockfish uses a fixed default thinking time of 0.5 seconds at every difficulty; the selected preset changes its strength, not its search-time limit. Skill adaptation is not implemented. The computer does not automatically claim available optional draws, but automatic game endings still apply and the human can claim on their own turn. A failure to launch or configure Stockfish returns to the menu, while a failure while selecting a reply ends the current session without changing the committed position.

### Difficulty presets

`selectDifficulty()` displays these choices before selecting the human's color:

| Number | Preset | Stockfish Skill Level |
| --- | --- | ---: |
| 1 | Beginner | 0 |
| 2 | Casual (default) | 5 |
| 3 | Intermediate | 10 |
| 4 | Advanced | 15 |
| 5 | Maximum | 20 |

The labels are our own relative difficulty presets, not measured Elo ratings. Even Beginner can be challenging, since it still uses Stockfish, and play strength depends on the search conditions. Maximum means no artificial skill reduction, rather than unlimited thinking time. A selected difficulty remains active for the entire game. The applied skill level is shown on startup.

Example interaction:

```text
Turn: White
Enter starting square (or history/analyze/review/coach/quit/claim draw): e2
Enter destination square: e4
Detected move: e2e4
Confirm move? (y/n): y
Move committed: e2e4
```

After confirmation, the physical board is displayed with `Remaining differences: []` and, if the game has not ended, the next turn belongs to Black. Any response other than `y` or `yes` leaves the logical move uncommitted. If a placement does not match a unique legal move or confirmation is declined, the logical state is preserved and unresolved discrepancies cause recovery mode to begin. The simulator supports standard special moves, but the controller does not yet support real-time hardware transaction sequences.

### Game completion and draw claims

At the beginning of each playing iteration, the controller calls `game.getGameOutcome()` on the committed logical board. If the game is over, `displayGameOutcome()` announces the reason, winner or draw, and standard result, and the loop ends without prompting for another move. For example:

```text
Game over: Checkmate
Black wins!
Result: 0-1
Game ended.
```

If a draw claim is available in the current position, the prompt explains that the player may enter `claim draw`. Entering that command (or `claim`) ends the session with the corresponding claimed-draw result. An unavailable claim is rejected and the player's turn is preserved. The player may also ignore an available claim and continue playing. Neither a declined move confirmation nor physical recovery can trigger a game ending from an uncommitted placement. The controller records the official result in `finalOutcome` so that a claimed draw is exported correctly even when the board position itself is not automatically terminal.

### Game history and saving

Enter `history` at the starting-square or Stockfish-execution prompt to display all committed moves in Standard Algebraic Notation (SAN), without changing turns or requesting a new engine move. The same history is shown at the end of a session. A normal run of `autochess/ui/cli.py` automatically calls `game_history.saveGame()` at session end if at least one move has been committed or a documented game outcome exists. A file path is printed after a successful save. A session quit before any move or outcome is not saved. Programmatic calls to `runGame()` can opt into saving by supplying a `saveDirectory`; tests can use temporary directories instead of the real game archive.

### Position analysis and move review (Step 29)

Enter `analyze` at either the starting-square prompt or the Stockfish-execution prompt to evaluate the current committed position. The controller displays the evaluation, the best move in SAN and UCI notation, and the search depth (when provided). Enter `review` to evaluate the positions immediately before and after the last committed move and display the best move that was available before it. This may review either a human or computer move; it does not rewind the game.

Example (illustrative scores, not fixed outcomes):

```text
Last move (White): e4 (e2e4)
Evaluation before: +0.30 (White advantage)
Evaluation after:  +0.40 (White advantage)
Best move before: e4
```

A positive value favors White and a negative value favors Black, regardless of whose turn it is. `+1.00` represents an evaluation of +100 centipawns, not necessarily an extra pawn of actual material. A forced-mate score is reported as a mate distance and winning color instead of a numeric pawn value; an already finished position has an exact game outcome.

`displayAnalysis()` reuses the connected Stockfish process in computer games. In two-player games it starts a temporary process only when an analysis command is requested, and stops it afterward. Analysis requires the local executable in either mode; a missing engine or failed analysis is reported without committing a move. If a computer move is already pending, the controller keeps that reply pending unchanged. Analysis is optional and does not automatically slow down every move. It is not available at recovery prompts or after the game loop has ended, and analysis results are not yet added to PGN annotations.

### Interactive chess coaching (Step 30)

Enter `coach` at either the starting-square or Stockfish-execution prompt. Unlike `review`, which always analyzes the last move by either side, coaching in Stockfish mode finds the human player's most recent committed move, even if the computer has already replied. In two-player mode it coaches the latest move by either player. If the selected player has not made a move yet, there is nothing to coach and the engine is not started or queried.

The controller calls `coach.coachLastMove()` and displays the move, classification, before/after evaluations, estimated centipawn loss (if applicable), recommended move, feedback and grounded advice. It uses the same engine lifecycle and temporary full-strength options as the analysis commands. Coaching is requested manually, does not change either board or the game history, and does not alter the opponent's pending move or difficulty. Each game keeps a `coachingCache` of successful results indexed by the starting position and committed moves up to the reviewed move. Repeating `coach` for the same move reuses its original feedback instead of conducting a new search that might cross a classification threshold. A different move receives a fresh analysis. The cache is discarded at session end.

Example (illustrative scores):

```text
Coaching (White): a4 (a2a4)
Classification: Inaccuracy
Evaluation before: +0.30 (White advantage)
Evaluation after:  -0.15 (Black advantage)
Estimated centipawn loss: 45
Best move before: e4
Feedback: The engine found a stronger alternative. Look for improvements before committing.
Advice: Consider e4. This move occupies a central square.
```

### Entering special moves

Enter ordinary captures and en passant using the usual origin and destination. To castle, enter the king's origin and destination, such as `e1` to `g1` or `e1` to `c1`; the simulator performs the corresponding rook movement. When a pawn reaches its promotion rank through a legal move, the controller prompts for `q` (queen), `r` (rook), `b` (bishop), or `n` (knight). Press Enter to choose a queen, or type `cancel` to leave both boards unchanged. All completed moves still require confirmation.

### Application states and recovery mode

`autochess/ui/cli.py` defines two state constants, `PLAYING` and `RECOVERY`. The `state` variable determines which branch of the main loop runs. In `PLAYING`, the controller accepts movement input and may commit a confirmed legal move. In `RECOVERY`, it calls `recoverBoard()` to offer automatic restoration, manual correction, or quitting. It does not run move detection or call `gameBoard.push()` in this state.

The `displayPhysicalState(physicalBoard, gameBoard)` helper displays the physical board, prints a summary of mismatches and detailed correction information, then returns the list of mismatch dictionaries. Both states use it, so their reporting stays consistent.

For example, moving the black pawn from b7 to b6 during White's turn reports:

```text
Remaining differences: ['b7', 'b6']
b7: Expected p, detected .
b6: Expected ., detected p
```

These details guide manual correction; they do not automatically modify the physical board or commit a logical move.

The controller enters `RECOVERY` and displays this menu:

```text
1. Restore the board (default)
2. Correct pieces manually
3. Quit
Select an option [1]:
```

Selecting option 1, typing `restore`, or pressing Enter calls `restorePhysicalBoard(physicalBoard, gameBoard)`. This function obtains the expected piece for each mismatched square and uses `board.placePiece()` or `board.removePiece()` to correct the simulator's placement. It restores the **last committed position**, not the starting position, and preserves the logical board, turn, and move history. Automatic correction is a simulator convenience; real physical hardware will still require the player to reposition pieces.

Selecting option 2 starts manual correction, where the following commands are available:

| Command | Physical action |
| --- | --- |
| `place b7 p` | Put a black pawn on b7. |
| `remove b6` | Clear b6. |
| `back` | Return to the recovery menu. |
| `quit` | End the application. |

Commands and square names are case-insensitive; piece symbols are case-sensitive. After every valid correction, the controller recomputes all discrepancies. Invalid commands or inputs are rejected without changing the logical state or editing any squares. If a correction is validly formatted but incorrect, the board remains in recovery until it is fixed.

Once the simulator restores the position automatically or both manual corrections in this example have been performed, the application reports `Remaining differences: []` and `Board synchronized. Resuming game.` `recoverBoard()` returns `True`, so the controller returns to `PLAYING`, and White still has the turn. Choosing to quit in recovery returns `False` and ends the application. A logical move cannot be committed merely by creating a legal resulting placement while in recovery.

The simulator publishes complete compound placements in one operation, which avoids premature recovery during a requested special move. Real physical sensing will produce intermediate placements; the current prototype does not yet distinguish all of those from invalid placement (in particular, a rook-first castling sequence can resemble an ordinary legal rook move). A real-hardware transaction and completion policy remains a future milestone.

### Why use `if __name__ == "__main__":`?

Each Python module guards its standalone demonstration or entry-point code with this statement. It means that the demonstration runs when the file is executed directly, but not when another module imports it. For example, using `from autochess.core import board` makes its functions available without launching its terminal input loop.

## 8. `autochess/ai/engine.py` - Stockfish interface

Stockfish is the offline chess engine we will use for opponent moves and analysis. The Windows development copy is installed at `engines/stockfish/stockfish/stockfish-windows-x86-64-universal.exe` (Stockfish 19). `STOCKFISH_PATH` is constructed with `pathlib.Path` from the shared repository path in `autochess/paths.py`, so launching the script does not depend on the terminal's current directory.

### `startEngine(enginePath=STOCKFISH_PATH)`

Checks that the executable exists and starts Stockfish using `chess.engine.SimpleEngine.popen_uci()`. It returns the connected engine object. The optional path parameter allows another tested executable to be supplied later, for example an ARM64 build on a Raspberry Pi. Start the engine once for an entire game rather than restarting it for every move.

### `configureDifficulty(engine, difficulty)`

Uses the `DIFFICULTY_PRESETS` dictionary to map a selected preset to a Stockfish Skill Level. The function checks the engine's advertised UCI options and supported range, then calls `engine.configure()` with `UCI_LimitStrength=False` and the selected `Skill Level`. Disabling Elo limiting is necessary because it takes precedence over Skill Level when enabled. The installed Stockfish 19 advertises a Skill Level range of 0–20; the exact configuration was verified using the real engine. Unsupported options or ranges raise an error rather than silently playing at an unexpected strength. The function returns the configured skill level for display in the controller.

### `getEngineMove(engine, gameBoard, thinkTime=0.5)`

Validates the thinking-time limit, returns `None` if the logical game has already ended automatically, or calls `engine.play()` with a `chess.engine.Limit(time=thinkTime)`. It returns the recommended `chess.Move` only if the move is legal in the current logical position; a missing or illegal recommendation raises an error. Invalid thinking times also raise an error. It does not push the move, edit the physical board, or advance the turn. Multiple requests can use the same engine process.

### `analyzePosition(engine, gameBoard, thinkTime=DEFAULT_ANALYSIS_TIME)`

Uses `engine.analyse()` rather than `engine.play()` to obtain the engine's evaluation of the logical board. The default time limit is one second. The request temporarily uses Stockfish Skill Level 20 with strength limiting disabled, independent of the chosen opponent difficulty. `python-chess` restores the configured playing options on subsequent commands; the analysis does not permanently reconfigure the opponent.

The response dictionary contains:

| Key | Meaning |
| --- | --- |
| `centipawns` | Integer evaluation from White's perspective, or `None` for a mate score/decisive terminal position. |
| `mateIn` | Signed mate distance (positive for White mating, negative for Black mating), or `None`. |
| `bestMove` | First move of the engine's principal variation, validated against the legal moves. |
| `depth` | Reported search depth in plies, or `None` if unavailable. |
| `outcome` | Exact result dictionary from `game.getGameOutcome()` for a finished game, or `None`. |

The engine reports a point-of-view score, so `score.white()` is used to consistently normalize the sign. Centipawn and mate scores remain separate; we do not replace mate scores with arbitrary large numbers. Terminal positions are handled without an engine search, and missing scores or invalid recommendations are rejected. The returned evaluation is an estimate at the available search time, not a guarantee of the objectively best move.

### `analyzeLastMove(engine, gameBoard, thinkTime=DEFAULT_ANALYSIS_TIME)`

Returns `None` if no move has been committed. Otherwise, it copies the logical board (including its move stack), pops the last move from the copy, records that move's SAN notation, and calls `analyzePosition()` on the before and after positions. The result contains the `move`, `moveSan`, `playerColor`, `before`, `after`, and `bestMoveSan` for the original position. Both evaluations use White's perspective so that they can be compared directly without a sign change at the turn boundary. The original board, move history, and physical placement remain unchanged. Separate time-limited searches can vary, so these values should not be treated as an exact measurement of move quality. Because two searches may be needed, a review takes roughly twice the analysis time.

### `stopEngine(engine)`

Requests a clean engine shutdown using `engine.quit()`. If the engine has already terminated, it closes the remaining connection. Use it in a `finally` block when a game or demonstration ends.

The standalone demonstration requests a playing move and a position evaluation. The `if __name__ == "__main__":` guard prevents the demonstration from starting an engine process merely because another module imports `autochess/ai/engine.py`. A `try/finally` block ensures the demonstration calls `stopEngine()` even if a move or analysis request raises an exception.

```powershell
python -m autochess.ai.engine
```

Example: `Stockfish recommends: e2e4`. The chosen move can vary. We have verified that the real installed engine returns multiple legal recommendations using a single running process without modifying the logical board. The controller now uses these functions in human-versus-computer games. The Windows executable is a development dependency, not a Raspberry Pi executable.

## 9. `autochess/storage/game_history.py` - Game records and PGN export (Step 28)

The logical `chess.Board` already contains a `move_stack`: every move committed by `gameBoard.push()`. We use that stack as the single source of truth rather than storing a second list that could fall out of sync with the chess rules. The simulated physical board is never used to construct the record.

### `formatMoveHistory(gameBoard)`

Creates a replay board with `gameBoard.root()`, then walks through `gameBoard.move_stack`. For each move, it adds the full-move number as needed, calls `replayBoard.san(move)` to convert the move into readable chess notation, and pushes the move onto the replay board before processing the next move. This respects captures, check, checkmate, castling, and promotion, while leaving the original board unchanged. For example, `d2d4`, `g8f6`, `c2c4`, and `e7e6` become `1. d4 Nf6 2. c4 e6`.

### `saveGame(gameBoard, outcome=None, whiteName="White", blackName="Black", difficulty=None, directory=GAMES_DIRECTORY)`

Uses `chess.pgn.Game.from_board()` to convert the full committed move stack into Portable Game Notation (PGN), a standard text format for exchanging chess games. The logical starting position and legal moves are retained, including FEN setup information when a game starts from a custom position. The function adds headers for the date, participants, result, termination and AutoChess outcome reason, plus the selected difficulty in Stockfish games. It creates the `games/` directory if necessary, writes a uniquely named `.pgn` file, and returns its path.

PGN result values are `1-0` (White won), `0-1` (Black won), `1/2-1/2` (draw), and `*` (unfinished). Quitting an active session is not treated as resignation or a draw. When an explicit draw claim has been accepted, the controller passes its result to `saveGame()` rather than relying on the automatic chess outcome alone. A save error is reported without changing the logical position.

An example record from a game ended with `quit`:

```pgn
[Event "AutoChess"]
[Site "Local"]
[Date "2026.12.27"]
[Round "?"]
[White "Human"]
[Black "Stockfish 19"]
[Result "*"]
[Termination "unterminated"]
[AutoChessReason "UNFINISHED"]
[AutoChessDifficulty "Beginner"]

1. d4 Nf6 2. c4 e6 *
```

The files can be opened with a text editor or imported by chess software supporting PGN. Saving occurs when the game loop exits normally (including quitting, an official result or a handled engine error). Abrupt termination, reloading saved games into AutoChess, and game analysis are not yet implemented.

## 10. `autochess/ai/coach.py` - Interactive chess coaching (Step 30)

This module converts the raw results of `engine.analyzeLastMove()` into useful feedback. It separates coaching decisions from the Stockfish connection, the board simulator, and the terminal interface. The current implementation is a deterministic, offline, rule-based coach; it does not use a language model or attempt to invent a detailed strategic explanation.

### `calculateCentipawnLoss(beforeScore, afterScore, playerColor)`

Both evaluations are from White's perspective. White loses advantage when the score decreases, while Black loses advantage when the score increases. For White, estimated loss is `max(0, beforeScore - afterScore)`; for Black, it is `max(0, afterScore - beforeScore)`. A negative measured loss is clamped to zero because two separate searches can report a position improvement. A missing numerical score returns `None`.

### `classifyMove(centipawnLoss)`

The `MOVE_THRESHOLDS` constant defines these adjustable prototype categories:

| Estimated loss (centipawns) | Classification |
| ---: | --- |
| 0-10 | Excellent |
| 11-25 | Good |
| 26-50 | Inaccuracy |
| 51-100 | Mistake |
| 101 or more | Blunder |

These are not official chess ratings. They are intentionally simple and do not account for game phase, winning probability, or player skill. The loss is estimated from separate time-limited searches, not an exact comparison of all candidate moves at the same search depth. A move matching the engine's recommendation may still receive a different grade if the second search changes its evaluation; the advice explicitly identifies that case.

### `getMateStatus(analysis, playerColor)` and `gradeMove(moveAnalysis)`

`getMateStatus()` interprets a forced-mate score or a decisive terminal outcome from the moving player's perspective: `1` for a win, `-1` for a loss, and `0` otherwise. `gradeMove()` calculates the numerical grade when both scores are numeric, and handles mate situations qualitatively instead of assigning arbitrary large centipawn losses. A discovered or retained mating line is rated Excellent, a lost mating line Mistake, and a newly reported opponent mate Blunder. Positions already reporting an opponent mate are not numerically graded even if the mate disappears from the next search. A terminal draw has an exact score of zero. Mate distances are not used to compare how quickly mate can be forced. The result contains the classification, estimated centipawn loss (or `None`), and feedback.

### `getReviewBoard(gameBoard, playerColor=None)` and `coachLastMove(stockfish, gameBoard, playerColor=None, thinkTime=engine.DEFAULT_ANALYSIS_TIME)`

`getReviewBoard()` copies the full logical position and move history, then pops moves from that copy until it reaches the most recent move by the requested color, or the most recent move overall if no color was specified. It returns `None` when no matching move has been committed. `coachLastMove()` uses that position with `engine.analyzeLastMove()` to evaluate the move, grades it, and produces advice using the recommended alternative in the original pre-move position. It returns the analysis fields plus `classification`, `centipawnLoss`, `feedback` and `advice`. It never mutates the actual board.

### `describeAlternative(previousBoard, move, fallback=...)`

Descriptions are based on facts that can be checked using chess rules, including captures (including en passant), castling, promotion, check, and occupying one of the four central squares. If the alternative has no such feature, the coach simply reports the engine preference. It does not claim that a particular feature is the reason Stockfish chose the move, nor does it generate unsupported strategic explanations. Coaching is currently on demand during gameplay, with no adaptive thresholds, full-game coach review, automatic coaching after every move, or PGN annotations yet.

## 11. `autochess/training/puzzles.py` and `autochess/importers/import_puzzles.py` - Tactical puzzle trainer (Step 31A)

The puzzle trainer is a separate offline activity, not a normal game or engine opponent. Choose option 3 in the main menu, select a difficulty and an available theme (or Any), and solve positions using the same starting-square/destination-square inputs as ordinary play. Enter `hint` for the piece's starting square, repeat `hint` for the stored solution move and a fact-based explanation, `skip` to leave the current puzzle, or `quit` to leave training. The trainer automatically executes the stored opponent response for multi-move puzzles. Incorrect attempts automatically restore the simulated physical board to the last correct position. A legal alternate move delivering actual checkmate is also accepted, including alternate mating promotions. Entering a move submits the puzzle attempt without the normal game confirmation prompt.

### Puzzle source and storage

The [Lichess open puzzle database](https://database.lichess.org/#puzzles) provides millions of rated and tagged positions published under CC0. AutoChess uses the seven-column subset `PuzzleId,FEN,Moves,Rating,Themes,Difficulty,Source`. See [data/README.md](../data/README.md) for attribution and the import instructions. The bundled starter file has thirteen validated puzzles: nine locally constructed unrated exercises and four official Lichess samples. The development workspace could not connect to the download server, but the current local `data/puzzles.csv` has since been verified to contain 10,000 records and occupy 1,476,603 bytes. To install or refresh the collection from a network-enabled PowerShell terminal:

```powershell
python import_puzzles.py
```

The default imports 10,000 puzzles, 2,500 in each of four rating bands (Beginner below 1200, Intermediate 1200-1599, Advanced 1600-1999, Expert 2000+). These are our own training labels rather than calibrated skill levels. Rows must have popularity of at least 70 and at least 10 plays by default, a valid starting board, and a legal alternating solution line. Theme counts are not balanced, so availability varies by difficulty. The popularity and minimum plays can be changed with `--min-popularity` and `--min-plays`; the count can be changed with `--count`. The importer streams and decompresses the official source incrementally, stops when all quotas are filled, retains only the compact subset, and never stores the full compressed archive. It uses Python 3.14+'s built-in `compression.zstd`. If the remote connection is unavailable but the source was downloaded manually, use `--source "C:\path\to\lichess_db_puzzle.csv.zst"` or a decompressed CSV. The existing collection is not replaced unless the requested number of qualifying rows is found. An imported `data/puzzles.csv` takes precedence over `data/starter_puzzles.csv`.

### `Puzzle`, `parsePuzzle(row)` and `loadPuzzles(path=None)`

`Puzzle` holds a validated position, rated (or unrated) metadata, and an immutable sequence of `chess.Move` objects. `parsePuzzle()` validates the supplied FEN, every move in the solution, and the sequence length. `loadPuzzles()` verifies the CSV format and rejects duplicate IDs and invalid rows. Lichess FEN describes the position before the opponent's initial move. `Puzzle.startingBoard()` creates a `chess.Board` from the FEN, pushes that first move, and presents the resulting position to the player. The remaining sequence alternates player solutions and stored opponent replies.

### `filterPuzzles(collection, difficulty=None, theme=None)` and `selectPuzzle(collection, progress)`

Difficulty and theme filters restrict the collection to matching rows. The menu only lists filters that actually have available puzzles. Selection prefers puzzles without a previous successful attempt, choosing randomly among them; solved puzzles can be practiced again when unsolved positions run out. Each position is removed from the current session pool after an attempt so the same puzzle does not repeat within that session.

### `runPuzzle(puzzle)` and `runTrainer(puzzlePath=None, progressPath=PROGRESS_PATH)`

`runPuzzle()` initializes both boards from the puzzle start, simulates movements using `simulation.simulatePhysicalMove()`, and uses `reconciliation.detectMove()` to identify the movement independently. Only the expected solution move or a legal immediate checkmate is committed; other moves are rejected and `reconciliation.restorePhysicalBoard()` restores the simulated placement. The restoration helper is shared with normal gameplay. After a correct player move, the stored opponent reply is simulated, detected and committed, unless the puzzle is completed. `runPuzzle()` returns a result dictionary and both final boards. Hints are derived from the stored solution and `coach.describeAlternative()`, not an extra engine search. This makes puzzles fast and playable offline without a Stockfish executable. A fixed tactical line is used rather than searching all other viable alternatives or defenses.

`runTrainer()` handles filters, puzzle selection, training sessions and progress saves. `loadProgress()`, `recordAttempt()` and `saveProgress()` maintain a JSON mapping of puzzle ID to `attempts`, `solved`, `wrongMoves`, and `hints`. `attempts` counts sessions ended by solving, skipping or quitting a puzzle, and `solved` counts successful attempts including those with hints. The menu displays unique solved puzzles in the active collection. Saves replace the JSON only after writing a complete temporary file; an invalid existing file is reported rather than silently reset. The trainer does not yet adjust difficulty automatically, compute Elo, analyze alternative correct lines or save puzzle attempts as PGN. Progress is saved at attempt completion, not during abrupt shutdown.

## 12. `autochess/training/openings.py` and `autochess/importers/import_openings.py` - Opening practice (Step 31B)

Opening practice is an offline training mode based on recorded opening lines. Select option 4 from the main menu. Search by a partial opening name, family and variation words, or ECO code (for example `sicilian najdorf`, `queens gambit`, `B90`, or `grunfeld defence`). Search ignores case, accents, apostrophes and punctuation, and treats British `defence` as `defense`. Enter with no query to browse all lines. Results are paginated in groups of 12, numbered across the entire result set, and include the ECO code, name and length in plies (half-moves). Use `next`, `previous`, `search`, `view <number>` to preview the complete line, or select the desired number.

### Complete opening catalogue

The [Lichess chess-openings repository](https://github.com/lichess-org/chess-openings) provides a CC0 catalogue of opening names and PGN sequences grouped into five ECO volumes (`a.tsv` through `e.tsv`). The source presently contains approximately 3,865 records and is under half a megabyte as TSV, so no sampling or difficulty filter is required. The import utility reads all five volumes, strictly validates every move starting from the standard chess position, and saves all distinct ECO/name/move-order combinations in `data/openings.tsv`. Exact duplicates are removed; multiple move orders with the same name remain separate and selectable. The workspace includes a local starter catalogue of 49 legally validated representative lines. The full catalogue has now been imported and verified locally (3,865 lines). To import or refresh it from a network-enabled terminal:

```powershell
python import_openings.py
```

If needed, download and extract the source repository and pass `--source-dir` pointing to the folder containing all five TSV files. No additional dependency is needed. Only a successfully read and validated five-volume collection replaces the previous imported file. `data/openings.tsv` takes precedence over `data/starter_openings.tsv`.

### `Opening`, `parseOpening(row)` and `loadOpenings(path=None)`

An immutable `Opening` contains an ECO code, a name, the legal move sequence, and its normalized SAN line. `parseOpening()` uses `chess.Board.parse_san()` on every move token, rejecting malformed or illegal continuations rather than silently accepting partial lines. `openingId` hashes the ECO code, name and UCI sequence to give each distinct line a stable identity. `readOpenings()` checks required TSV columns and deduplicates only identical records; `loadOpenings()` selects the imported or starter collection.

### `normalizeSearch(text)`, `searchOpenings(collection, query)` and `selectOpening(collection)`

The search normalizes alternate spellings and punctuation, matches every search token against the opening name and ECO code, and sorts exact or family-prefix matches first. The terminal selector displays a page at a time and can preview any result before selection. A different move order with an identical opening name is preserved and can be previewed separately.

### `runOpening(opening, side="white", mode="guided")`

Choose White, Black, or both sides. The trainer automatically simulates and independently verifies the recorded moves of the side you are not practicing. In guided mode, the next move and an observable description of its features are shown on each turn; in recall mode they are hidden unless you enter `hint` (first the origin square, then the move) or `line` (the entire sequence). If the chosen line has only a White move, Black practice is unavailable. A submitted legal move that differs from the selected line is reported as a deviation, not a bad or illegal chess move. The existing simulation and reconciliation helpers restore the physical board without changing logical history. Completing the recorded line finishes the exercise and displays its SAN sequence; `quit` returns to the opening search. Use `quit` at the search prompt to return to the main menu.

### Progress tracking

`runTrainer()` calls the search and practice functions and saves an attempt after the line is completed or quit. `loadProgress()`, `recordAttempt()` and `saveProgress()` maintain `data/opening_progress.json` with a stable identity for each line and selected side, including attempts, guided and recall completions, deviations, and hints/line reveals. These completions are practice records, not proof of mastery. The JSON is separate from puzzle progress and game saves. No Stockfish process or internet access is required for ordinary opening training. Alternate legal move orders are only accepted by selecting a separately recorded line; the trainer does not yet build a repertoire tree, classify live games by opening, or provide detailed strategic explanations. Guided advice describes verifiable move features without claiming that the opening was independently recommended by Stockfish.

## 12A. `autochess/ui/desktop.py` and `autochess/ui/session.py` - Desktop GUI (Step 32)

Launch the graphical application separately from the existing terminal application:

```powershell
python gui.py
```

The initial desktop UI uses Tkinter, which was verified in the installed Windows Python environment, so no new package is required. The application supports a resizable board with coordinates, legal-move indicators, last-move highlights, board flipping, move history, analysis and coaching feedback. The three tabs provide:

- **Play:** Choose Stockfish or two players, choose difficulty and color, and select Start game. Click a piece and then its destination. The GUI simulates and verifies the move, commits it immediately if valid, and highlights the moved squares; invalid moves are restored automatically. Automatic Stockfish replies can be disabled to display a pending reply until Apply reply is selected. Analyze evaluates the current position; Coach reviews the latest applicable player move. End & save exports the PGN to the existing games folder.
- **Tactics:** Filter by difficulty and tactical theme, start a puzzle, click moves and request hints. The GUI plays the recorded opponent replies and saves attempts in the existing puzzle progress file. The imported local collection contains 10,000 puzzles.
- **Openings:** Search by name, partial name or ECO code, browse paginated results, select a line, and choose White, Black or Both. Guided mode shows the next move; Recall mode asks you to remember the line. Hint and Show line help during practice. The imported local catalogue contains 3,865 lines. Progress is saved in the existing opening progress file.

### GUI file responsibilities

`autochess/ui/session.py` owns an independent `BoardSession` with the simulated physical board, legal chess board, turn, optional training line, hint count and completion state. It uses the existing simulation and reconciliation modules to detect and commit moves, not a second implementation of chess rules. It restores the last accepted position if a move is illegal or does not match a training line. This file contains no Tkinter code and can be tested independently.

`autochess/ui/desktop.py` owns the desktop window and translates clicks and buttons into session actions. `ChessBoardView` draws the board and maps screen coordinates to chess squares; `AutoChessApp` manages mode selection, controls, pending opponent moves, the history, feedback and save operations. Engine searches and catalogue loading run on a worker thread; window updates happen on the main Tkinter thread. Completed sessions and ended attempts use the same PGN and progress functions as the terminal app.

This is a first graphical simulator, not yet a physical-board interface. Clicking replaces sensor input, and highlighted squares stand in for future LED guidance. The GUI does not yet expose the terminal application's raw placement/recovery controls, drag-and-drop or saved-game reopening. Coaching is on demand, and the evaluation is based on a time-limited Stockfish search. Tkinter and the native chess-symbol font are development choices; the final Raspberry Pi interface may differ.

## 13. Automated regression tests

### `tests/test_special_moves.py`

This file uses Python's built-in `unittest` framework. It creates specific legal starting positions using FEN (Forsyth-Edwards Notation), rather than requiring entire games to be played manually to reach each special-move scenario. The tests cover captures, both castling directions for both colors, en passant for both colors, all four promotions for both colors with and without captures, and rejection of illegal special moves. They also verify that incomplete manually constructed placements are not detected as completed moves in the tested scenarios, that confirmation and cancellation work, and that recovery preserves the logical state and move history.

Run the tests from the project root:

```powershell
python -m unittest -v tests.test_special_moves
```

This suite contains 10 test methods, many with multiple subcases. It requires no additional test library or hardware.

### `tests/test_game_outcomes.py`

Contains 12 test methods covering active games, both checkmate winners, every automatic draw category, the distinction between current-position claims and unsupported prospective claims, explicit claims and rejected claims, game completion after a confirmed move, and preservation of the logical state when a mating move is declined.

### `tests/test_engine.py`

Contains 12 tests for engine startup and missing executable handling, legal move recommendations without commitment, finished-game handling, invalid time limits, invalid engine responses, clean shutdown, difficulty configuration, and unsupported strength settings. These use mock engine objects, so the automated tests do not require an installed Stockfish executable. The separate standalone demonstration and live integration checks use the real local engine.

### `tests/test_ai_game.py`

Contains 15 tests for human-versus-computer mode, playing either color, manual and automatic physical execution of the engine reply, rejection of an alternative legal reply, retaining the selected reply through recovery, invalid input, quitting with an uncommitted reply, computer promotion and checkmate, engine startup/shutdown and failure handling, difficulty menu validation, and configuration failure handling. These use a mock Stockfish process; separate live tests have verified that the real Stockfish 19 works in the interactive menu for both colors and accepts all five difficulty presets.

### `tests/test_game_history.py`

Contains 11 tests for readable SAN history, preservation of the logical board, custom initial positions and promotion, unique filenames, viewing history during play, excluding unconfirmed moves, checkmate, claimed and automatic draws, Stockfish color and difficulty metadata, empty sessions, and save errors. Exported PGNs are parsed back using `chess.pgn.read_game()` and checked against the original moves and final position. The tests write only to temporary directories.

### `tests/test_position_analysis.py`

Contains 14 tests for centipawn and mate score normalization, temporary full-strength options, preservation of committed game history, terminal and claimable positions, validation of engine results and time limits, before/after move review, pending opponent replies, no-move review, temporary engine lifecycle in two-player games, and analysis failure handling. Tests use mock engines; separate live checks verify actual Stockfish position analysis and restoration of the Beginner playing skill.

### `tests/test_coach.py`

Contains 19 tests for classification boundaries, color-aware loss calculations, clamping improvements, forced mate and terminal results, selecting the correct player's last move, unchanged game history, fact-based alternative descriptions, coaching after an opponent reply, preserving pending engine moves, reusing successful same-move coaching results while analyzing new moves separately, two-player temporary engines, and handling unavailable or failed coaching. Separate live checks verify coaching using the local Stockfish executable and retaining the opponent's difficulty.

### `tests/test_puzzles.py` and `tests/test_import_puzzles.py`

Contain 25 additional tests: all starter solutions are played through the simulator, including multi-step lines, both player colors, alternative mating promotion, incorrect legal and illegal attempts, hints, cancellation, filters, selection, progress persistence, and main-menu navigation. Import tests validate compact columns, rating quotas, popularity and play-count thresholds, deduplication, malformed solutions, preservation of existing collections on failure, and early stream termination. Compressed input is tested using local and mock nonseekable network streams; the user's local 10,000-row imported collection is now present.

### `tests/test_openings.py` and `tests/test_import_openings.py`

Contain 24 additional tests for every starter opening line, partial-name and ECO search, accent/apostrophe normalization, pagination and previews, move-order preservation, strict parsing, practice as White, Black or both, deviations and recovery, guided and recall hints, separate progress by side and mode, menu navigation, and all-volume local/mock-network import. The tests verify no Stockfish dependency and preserve an existing catalogue if any input volume fails. The full live catalogue import still needs a network-enabled terminal.

Run all suites together with:

```powershell
python -m unittest -v
```

The combined suite contains 157 test methods, including eight GUI-independent session tests and three Tkinter integration tests (which skip when no display is available), and four package-layout checks. A separate live smoke test verified actual Stockfish replies, analysis, coaching and both full catalogues. This is not yet a complete system acceptance or hardware test suite.

### `tests/test_project_layout.py`

Verifies that all root launchers delegate to their packaged implementations, that the terminal and import commands work from a different working directory, and that the data, engine, and PGN paths point to their original repository directories.

## 14. Development environment and running the project

The current Windows development environment has been verified with Python 3.15.3, `python-chess` 1.999, and its underlying `chess` package version 1.11.2. These are the versions installed locally, not yet a formal compatibility requirement for the Raspberry Pi or a locked dependency file.

### First-time setup (if needed)

From the project's root folder in PowerShell:

```powershell
python -m venv --prompt AutoChess .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If PowerShell blocks the activation script, you can run the virtual environment's Python interpreter directly, without changing the execution policy:

```powershell
.\.venv\Scripts\python.exe main.py
```

### Run the current modules

After activating the environment, run:

| Command | What it demonstrates |
| --- | --- |
| `python gui.py` | Native graphical version of the game, puzzle and opening trainers |
| `python main.py` | Terminal version of human versus Stockfish, two-player chess, tactical puzzles, or opening practice |
| `python -m unittest -v tests.test_gui_session tests.test_gui` | GUI session and actual window integration tests |
| `python -m autochess.core.board` | Interactive raw physical placement changes |
| `python -m autochess.core.game` | Direct legal move validation |
| `python -m autochess.core.reconciliation` | Mismatch detection, move recognition and commitment |
| `python -m autochess.ai.engine` | Real local Stockfish connection and move recommendation |
| `python -m unittest -v tests.test_special_moves` | Automated tests for special moves, confirmation, and recovery |
| `python -m unittest -v tests.test_game_history` | Automated move history and PGN export tests |
| `python -m unittest -v tests.test_position_analysis` | Automated Stockfish position and move-review tests |
| `python -m unittest -v tests.test_coach` | Automated move grading and coaching tests |
| `python import_puzzles.py` | Stream and save a 10,000-puzzle local collection (network required for default source) |
| `python -m unittest -v tests.test_puzzles tests.test_import_puzzles` | Automated puzzle and import tests |
| `python import_openings.py` | Import the complete Lichess opening catalogue (network required for default source) |
| `python -m unittest -v tests.test_openings tests.test_import_openings` | Automated opening training and import tests |
| `python -m unittest -v` | Run all automated tests, including game outcomes and claims |

No Raspberry Pi, physical sensors, API key, or internet connection is required to run the software after dependencies are installed. Stockfish play, position analysis, and coaching require the local Stockfish executable. Basic two-player play, puzzle and opening training, and the automated regression tests remain independent of it.

## 15. Current progress and next steps

### Implemented and demonstrated

- [x] Python development environment
- [x] Empty simulated board and standard starting placement
- [x] Coordinate conversion and raw physical movement
- [x] Independent logical game state using `python-chess`
- [x] Legal move validation for ordinary UCI moves
- [x] Comparison of all 64 physical and logical squares
- [x] Detailed discrepancy reporting for expected and detected pieces
- [x] Recognition of a unique legal move from physical placement
- [x] Move commitment in the reconciliation demonstration
- [x] Interactive application entry point displaying both boards and confirming detected moves
- [x] Physical movement input validation in both terminal loops
- [x] Individual piece placement and removal functions
- [x] Application states and guided physical board recovery without altering logical history
- [x] One-step automatic restoration of simulated placement, with optional manual recovery
- [x] Complete simulated capture, castling, en passant, and promotion transactions
- [x] Repeatable special-move regression test suite
- [x] Automatic game completion detection and explicit current-position draw claims
- [x] Repeatable game outcome regression test suite
- [x] Installed and verified the local Stockfish executable from Python
- [x] Reusable Stockfish lifecycle and legal move recommendation functions, with automated interface tests
- [x] Human-versus-Stockfish gameplay for either color with verified physical reply execution
- [x] Automated computer-game and engine-lifecycle regression tests
- [x] Five selectable Stockfish difficulty presets using validated UCI strength options
- [x] Step 28: Readable committed move history and automatic local PGN export
- [x] Step 29: Stockfish current-position analysis and before/after move review
- [x] Step 30: Color-aware move grading and on-demand coaching feedback
- [x] Step 31A: Offline tactical puzzle trainer, compact dataset importer, hints and persistent progress
- [x] Step 31B: Searchable opening catalogue, guided and recall practice, and full-data importer
- [x] Step 32: Initial desktop graphical interface with game, tactics and opening modes
- [x] Package organization refactor: grouped implementation and tests, stable root launchers, and shared runtime paths

The reconciliation logic has been tested with `e2e4`, `g1f3`, an illegal `e2e5` movement, an unchanged board, and the special-move cases in `tests/test_special_moves.py`. We have verified that detection leaves the logical position unchanged until commitment.

### Next software milestones

- [x] Connect physical simulation, detection and commitment in an interactive `autochess/ui/cli.py` controller.
- [x] Guide recovery of invalid physical placements without changing the last legal position.
- [x] Extend the simulated move workflow and test captures, castling, en passant and promotion.
- [x] Add initial game completion and draw handling.
- [ ] Extend draw claims to support proposed but unplayed moves if needed.
- [ ] Distinguish incomplete multi-step live sensor movements from invalid placements before entering recovery.
- [ ] Extend automated regression tests and add connection-state handling.
- [x] Create a reusable Stockfish interface.
- [x] Integrate Stockfish as the offline computer opponent, verifying its chosen moves and the physical placement of each reply.
- [x] Add configurable Stockfish difficulty and strength settings, with suitable development defaults.
- [x] Introduce game storage using PGN files (Step 28).
- [x] Step 29: Add Stockfish position analysis.
- [x] Step 30: Add basic coaching and feedback.
- [x] Step 31A: Introduce tactical puzzles, including a verified starter collection, a tested compact importer, and a local 10,000-row collection.
- [x] Step 31B: Add opening practice (full 3,865-line catalogue imported).
- [x] Step 32: Create the initial graphical user interface.
- [ ] Step 33: Persistent player profiles and training statistics.
- [ ] Step 34: Personalized training recommendations.
- [ ] Refine the graphical interface for real sensor and LED events.
- [ ] Replace the simulator with a real sensor adapter once the sensing hardware has been prototyped and validated.

The purpose of this incremental approach is to keep the chess logic independent of the hardware and ensure we understand each component before introducing the next one. Hardware choices and final AI inference requirements remain open engineering decisions in the design specification.

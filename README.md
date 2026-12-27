# AutoChess

**An offline smart chessboard and personal chess trainer.**

AutoChess combines a chess engine, tactical exercises, opening practice, and interactive coaching with a simulated physical board. The long-term goal is a standalone, modular 3D-printed chessboard that detects the exact piece on each square and guides players with LEDs.

The desktop software is functional today. Hardware integration is a future milestone.

![AutoChess desktop application showing the chessboard and game settings](docs/images/desktop.png)

## What works today

| Feature | Description |
| --- | --- |
| Play chess | Two-player mode or Stockfish, five difficulty levels, either color |
| Desktop GUI | Click-to-move board, legal destinations, move highlights, board flipping |
| Move verification | Separate physical placement and legal game state; captures, castling, en passant, promotion, and recovery |
| Analysis and coaching | Position evaluation, best-move suggestions, last-move reviews, and move grades |
| Tactical puzzles | Filter by theme and difficulty, receive hints, and track attempts |
| Opening practice | Search names or ECO codes, practice either side, guided or recall mode |
| Local storage | PGN game exports and persistent puzzle/opening progress |

The bundled starter datasets work offline. The development installation has also been verified with **10,000 tactical puzzles** and **3,865 opening lines** after importing the larger collections.

## Quick start

The project is currently developed and tested on Windows with Python 3.15.3 and Tkinter 9.0. Python 3.14 or newer is recommended if importing compressed puzzle data.

From the repository root in PowerShell:

```powershell
python -m venv --prompt AutoChess .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python gui.py
```

If activation is blocked, use the virtual environment's interpreter directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe gui.py
```

Tkinter is included in the tested Python installation. Confirm it is available with `python -m tkinter`. No extra GUI package is required.

To use the original terminal application instead:

```powershell
python main.py
```

### Install Stockfish (optional for basic play and training)

Stockfish is required for AI games, analysis, and coaching. It is downloaded separately rather than committed to Git.

1. Download a Windows x86-64 Stockfish build from the [official Stockfish site](https://stockfishchess.org/download/).
2. Extract the distribution and arrange the executable at the path expected by `autochess/ai/engine.py`:

   ```text
   engines/stockfish/stockfish/stockfish-windows-x86-64-universal.exe
   ```

   If you use another executable filename or platform, adjust `STOCKFISH_PATH` in `autochess/ai/engine.py`. The tested development engine is Stockfish 19.
3. Verify the engine connection:

   ```powershell
   python -m autochess.ai.engine
   ```

Two-player games, tactical puzzles, and opening practice work without Stockfish.

### Install the full training collections (optional)

The application uses the included starter files by default. Import the larger collections from Lichess while connected to the internet:

```powershell
python import_puzzles.py
python import_openings.py
```

The puzzle importer defaults to 10,000 puzzles; the opening importer validates all five ECO volumes. Imported data is then available offline. See [training data instructions and attribution](data/README.md) for local-source imports and custom collection sizes.

## How AutoChess works

Unlike an ordinary chess application, AutoChess is designed to keep the real piece placement separate from the accepted chess position.

```mermaid
flowchart TD
    A[GUI click or terminal input] --> B[Simulated physical board]
    B --> C[Detect move against legal game board]
    C --> D{Legal and accepted?}
    D -->|Yes| E[Commit to logical board]
    D -->|No| F[Restore or guide recovery]
    E --> G[Update board, turn, history and feedback]
    F --> B
```

- **Physical board:** an 8 × 8 character array representing where pieces are detected today.
- **Logical board:** a `chess.Board` from python-chess that records legal moves, turn, castling rights and history.
- **Reconciliation:** simulates each legal candidate and checks whether its resulting piece placement matches the detected physical board before committing it.
- **Future hardware:** sensors will replace simulated placement input, and LEDs will replace or supplement highlighted squares.

The terminal and desktop applications share the underlying chess, simulation, reconciliation, training, and persistence modules. Their user interaction and confirmation flows differ.

## Repository structure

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

The original design specification remains at the root as the historical project proposal. For function-by-function explanations, use the [software developer guide](docs/software-guide.md).

## Testing

Run all automated tests:

```powershell
python -m unittest -v
```

Run the GUI-focused suites:

```powershell
python -m unittest -v tests.test_gui_session tests.test_gui
```

The current baseline is **157 automated tests**, including board reconciliation, special moves, game outcomes, Stockfish interface, coaching, data imports, training workflows and four package-layout/launcher checks. Tkinter window tests skip if no graphical display is available. The main suite does not require a downloaded Stockfish executable or external dataset; live-engine behaviour was additionally checked in the development environment.

Individual developer demos can now be launched as package modules:

```powershell
python -m autochess.core.board
python -m autochess.core.game
python -m autochess.core.reconciliation
python -m autochess.ai.engine
```

## Local data and Git

Git tracks the application source, documentation, tests, dependency requirements, and small starter datasets. The following files are intentionally local and excluded:

| Path | Why it is excluded |
| --- | --- |
| `.venv/`, `__pycache__/` | Reproducible environment and generated caches |
| `engines/` | Large, separately installed Stockfish distribution |
| `data/puzzles.csv`, `data/openings.tsv` | Reproducible imported data |
| `data/*_progress.json` | Personal practice history |
| `games/` | Personal saved PGN games |

The ignore rules do not delete these files. Back up your game and training progress separately if you want to transfer it to another installation.

Before committing changes, inspect the status and run the tests:

```powershell
git status --short
python -m unittest -q
git add .
git diff --cached --stat
git commit -m "Describe the change"
```

No remote is required for local development. A remote and project license can be selected by the project owner before publishing.

## Development roadmap

| Step | Milestone | Status |
| --- | --- | --- |
| 1–30 | Simulated board, reconciliation, Stockfish, PGN and coaching | Complete |
| 31A | Tactical puzzle trainer and importer | Complete |
| 31B | Searchable opening practice and importer | Complete |
| 32 | Initial desktop GUI | Complete |
| 32 (refactor) | Group code into packages, centralize paths, and move tests into their own directory | Complete |
| 33 | Persistent player profiles and training statistics | Planned next |
| 34 | Personalized training recommendations | Planned |
| 35 | Hardware communication interface | Planned |
| 36 | Physical piece detection prototype | Planned |
| 37 | LED move guidance | Planned |
| 38 | Raspberry Pi deployment | Planned |
| 39 | Modular board fabrication and system testing | Planned |

The software is currently a simulator, not a validated hardware product. Coaching is engine-based and uses time-limited searches. Live piece identification, sensor recovery, LED communication, saved-game reopening, and personalized progression are not yet implemented.

## Documentation and acknowledgments

- [Software developer guide](docs/software-guide.md) — implementation details, examples and step-by-step walkthroughs.
- [Original system design specification](OpenBoard_System_Design_Specification.md) — project requirements, hardware concepts, and proposed architecture.
- [Training data documentation](data/README.md) — source attribution, import and storage details.
- [python-chess](https://python-chess.readthedocs.io/) — underlying chess rules, PGN and engine protocol.
- [Stockfish](https://stockfishchess.org/) — offline chess engine, installed separately.
- [Lichess open database](https://database.lichess.org/#puzzles) and [opening catalogue](https://github.com/lichess-org/chess-openings) — training data sources.

The project's own distribution license has not been selected. Third-party software and datasets retain their respective licenses and terms.

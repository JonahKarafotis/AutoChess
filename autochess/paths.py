"""Shared paths for the repository-local data, engines and saved games."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIRECTORY = PROJECT_ROOT / "data"
ENGINES_DIRECTORY = PROJECT_ROOT / "engines"
GAMES_DIRECTORY = PROJECT_ROOT / "games"

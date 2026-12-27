"""Stream a compact, rating-balanced subset of the CC0 Lichess puzzle database."""

import argparse
import csv
import io
import tempfile
from contextlib import contextmanager, ExitStack
from pathlib import Path
from urllib.request import urlopen

from autochess.training import puzzles


LICHESS_URL = "https://database.lichess.org/lichess_db_puzzle.csv.zst"
SOURCE_FIELDS = {"PuzzleId", "FEN", "Moves", "Rating", "Popularity", "NbPlays", "Themes"}


@contextmanager
def openPuzzleSource(source):
    # Read line by line, whether the input is a local CSV or compressed stream.
    with ExitStack() as stack:
        source = str(source)
        if source.startswith("https://"):
            raw = stack.enter_context(urlopen(source, timeout=60))
        else:
            raw = stack.enter_context(Path(source).open("rb"))

        if source.lower().endswith(".zst"):
            try:
                from compression import zstd  # Included in our Python 3.15 environment.
            except ImportError as error:
                raise RuntimeError("Compressed imports require Python 3.14+; use an extracted CSV instead.") from error
            try:
                raw = stack.enter_context(zstd.ZstdFile(raw, "rb"))
                yield stack.enter_context(io.TextIOWrapper(raw, encoding="utf-8-sig", newline=""))
            except (zstd.ZstdError, EOFError) as error:
                raise ValueError(f"Unable to decompress puzzle source: {error}") from error
        else:
            yield stack.enter_context(io.TextIOWrapper(raw, encoding="utf-8-sig", newline=""))


def selectRows(reader, count, minPopularity=70, minPlays=10):
    if count <= 0:
        raise ValueError("Puzzle count must be positive.")
    if not SOURCE_FIELDS.issubset(reader.fieldnames or ()):
        raise ValueError("Source is missing required Lichess puzzle CSV columns.")

    # Equal quotas across the four difficulty bands. Stop as soon as they fill.
    base, remainder = divmod(count, len(puzzles.DIFFICULTIES))
    quotas = {difficulty: base + int(index < remainder)
              for index, difficulty in enumerate(puzzles.DIFFICULTIES)}
    counts = dict.fromkeys(puzzles.DIFFICULTIES, 0)
    selected = []
    ids = set()
    for row in reader:
        try:
            rating = int(row["Rating"])
            difficulty = puzzles.difficultyForRating(rating)
            if counts[difficulty] >= quotas[difficulty]:
                continue
            if int(row["Popularity"]) < minPopularity or int(row["NbPlays"]) < minPlays:
                continue
            if row["PuzzleId"].strip() in ids:
                continue
            # Keep only fields required by our trainer, rather than URL, votes,
            # opening tags and other source metadata.
            compact = {key: row[key] for key in ("PuzzleId", "FEN", "Moves", "Rating", "Themes")}
            compact.update(Difficulty=difficulty, Source="Lichess")
            parsed = puzzles.parsePuzzle(compact)
        except (ValueError, KeyError, AttributeError, TypeError):
            continue
        selected.append(compact)
        ids.add(parsed.puzzleId)
        counts[difficulty] += 1
        if len(selected) == count:
            break

    if len(selected) != count:
        totals = ", ".join(f"{name}: {counts[name]}/{quotas[name]}" for name in puzzles.DIFFICULTIES)
        raise ValueError(f"Not enough qualifying puzzles ({totals}). Existing collection was not replaced.")
    return selected, counts


def writeCollection(rows, output):
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    tempPath = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                                         dir=output.parent, delete=False, suffix=".tmp") as file:
            tempPath = Path(file.name)
            writer = csv.DictWriter(file, fieldnames=puzzles.PUZZLE_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        tempPath.replace(output)
    finally:
        if tempPath is not None and tempPath.exists():
            tempPath.unlink()


def importPuzzles(source=LICHESS_URL, output=puzzles.PUZZLES_PATH, count=10000,
                  minPopularity=70, minPlays=10):
    with openPuzzleSource(source) as file:
        selected, counts = selectRows(csv.DictReader(file), count, minPopularity, minPlays)
    # Only publish the new archive after successfully finding every requested row.
    writeCollection(selected, output)
    return counts


def main():
    parser = argparse.ArgumentParser(description="Build a compact local Lichess tactical puzzle collection.")
    parser.add_argument("--source", default=LICHESS_URL, help="HTTPS URL or local CSV / CSV.ZST file.")
    parser.add_argument("--output", type=Path, default=puzzles.PUZZLES_PATH)
    parser.add_argument("--count", type=int, default=10000)
    parser.add_argument("--min-popularity", type=int, default=70)
    parser.add_argument("--min-plays", type=int, default=10)
    args = parser.parse_args()

    if args.count <= 0 or not -100 <= args.min_popularity <= 100 or args.min_plays < 0:
        parser.error("Use a positive count, popularity between -100 and 100, and nonnegative plays.")

    print(f"Collecting {args.count:,} puzzles from {args.source} ...", flush=True)
    try:
        counts = importPuzzles(args.source, args.output, args.count, args.min_popularity, args.min_plays)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Import failed: {error}\nThe existing puzzle collection was not replaced.\n")
    print(f"Saved {sum(counts.values()):,} puzzles to {args.output} ({args.output.stat().st_size / 1024:.1f} KiB).")
    for difficulty, count in counts.items():
        print(f"{difficulty.title()}: {count:,}")


if __name__ == "__main__":
    main()

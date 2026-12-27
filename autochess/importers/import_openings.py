"""Import all five CC0 Lichess opening files into a compact local TSV."""

import argparse
import csv
import io
import tempfile
from pathlib import Path
from urllib.request import urlopen

from autochess.training import openings


LICHESS_BASE = "https://raw.githubusercontent.com/lichess-org/chess-openings/master/"
VOLUMES = ("a.tsv", "b.tsv", "c.tsv", "d.tsv", "e.tsv")


def readVolume(filename, sourceDirectory=None):
    if sourceDirectory is not None:
        path = Path(sourceDirectory) / filename
        with path.open(encoding="utf-8-sig", newline="") as file:
            return openings.readOpenings(file, str(path))
    url = LICHESS_BASE + filename
    with urlopen(url, timeout=60) as response:
        with io.TextIOWrapper(response, encoding="utf-8-sig", newline="") as file:
            return openings.readOpenings(file, filename)


def writeCollection(collection, output):
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    tempPath = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=output.parent,
                                         delete=False, suffix=".tmp") as file:
            tempPath = Path(file.name)
            writer = csv.DictWriter(file, fieldnames=openings.OPENING_FIELDS, delimiter="\t")
            writer.writeheader()
            for opening in collection:
                writer.writerow({"eco": opening.eco, "name": opening.name, "pgn": opening.pgn})
        tempPath.replace(output)
    finally:
        if tempPath is not None and tempPath.exists():
            tempPath.unlink()


def importOpenings(sourceDirectory=None, output=openings.OPENINGS_PATH):
    collection = []
    seen = set()
    counts = {}
    for filename in VOLUMES:
        volume = readVolume(filename, sourceDirectory)
        # The source files correspond to the ECO volumes A through E.
        if any(opening.eco[0] != filename[0].upper() for opening in volume):
            raise ValueError(f"Unexpected ECO code in {filename}.")
        counts[filename] = len(volume)
        for opening in volume:
            if opening.openingId not in seen:
                collection.append(opening)
                seen.add(opening.openingId)

    # Publish only when every volume has been successfully loaded and validated.
    writeCollection(collection, output)
    return len(collection), counts


def main():
    parser = argparse.ArgumentParser(description="Import the full Lichess chess opening catalogue.")
    parser.add_argument("--source-dir", type=Path, help="Local directory containing all five TSV source files.")
    parser.add_argument("--output", type=Path, default=openings.OPENINGS_PATH)
    args = parser.parse_args()
    print("Loading and validating opening volumes A-E...", flush=True)
    try:
        total, counts = importOpenings(args.source_dir, args.output)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Import failed: {error}\nExisting opening catalogue was not replaced.\n")
    for filename, count in counts.items():
        print(f"{filename}: {count:,} distinct lines")
    print(f"Saved {total:,} opening lines to {args.output} ({args.output.stat().st_size / 1024:.1f} KiB).")


if __name__ == "__main__":
    main()

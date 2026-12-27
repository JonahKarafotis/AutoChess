import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from autochess.importers import import_puzzles
from autochess.training import puzzles


class PuzzleImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.output = self.root / "puzzles.csv"
        self.example = puzzles.loadPuzzles(puzzles.STARTER_PATH)[0]
        self.fields = ["PuzzleId", "FEN", "Moves", "Rating", "RatingDeviation", "Popularity",
                       "NbPlays", "Themes", "GameUrl", "OpeningTags", "DailyDate"]

    def row(self, id, rating, popularity=90, plays=100):
        return {"PuzzleId": id, "FEN": self.example.fen,
                "Moves": " ".join(move.uci() for move in self.example.moves), "Rating": str(rating),
                "RatingDeviation": "70", "Popularity": str(popularity), "NbPlays": str(plays),
                "Themes": "mate mateIn1", "GameUrl": "https://example.invalid/game", "OpeningTags": "", "DailyDate": ""}

    def fixture(self, rows):
        output = io.StringIO(newline="")
        writer = csv.DictWriter(output, fieldnames=self.fields)
        writer.writeheader()
        writer.writerows(rows)
        return output.getvalue()

    def balancedRows(self):
        return [self.row(f"id{i}", rating) for i, rating in enumerate([900, 1300, 1700, 2300])]

    def testImportSelectsBalancedRatingBucketsAndCompactColumns(self):
        source = self.root / "source.csv"
        rows = [self.row("too-unpopular", 900, popularity=69), self.row("too-few", 1300, plays=9),
                self.row("bad", 1700), *self.balancedRows(), self.row("extra-beginner", 1100)]
        rows[2]["Moves"] = "e2e5 a1a8"
        source.write_text(self.fixture(rows), encoding="utf-8")
        counts = import_puzzles.importPuzzles(source, self.output, 4)
        self.assertEqual(counts, dict.fromkeys(puzzles.DIFFICULTIES, 1))
        collection = puzzles.loadPuzzles(self.output)
        self.assertEqual([p.puzzleId for p in collection], ["id0", "id1", "id2", "id3"])
        self.assertTrue(all(p.source == "Lichess" for p in collection))
        with self.output.open(newline="", encoding="utf-8") as file:
            self.assertEqual(tuple(csv.DictReader(file).fieldnames), puzzles.PUZZLE_FIELDS)

    def testDuplicateIdsDoNotCountTowardQuota(self):
        rows = [self.row("same", 900), self.row("same", 1300), *self.balancedRows()]
        selected, counts = import_puzzles.selectRows(csv.DictReader(io.StringIO(self.fixture(rows))), 4)
        self.assertEqual(len({row["PuzzleId"] for row in selected}), 4)
        self.assertEqual(counts, dict.fromkeys(puzzles.DIFFICULTIES, 1))

    def testStreamingSelectionStopsOnceQuotasFilled(self):
        class Reader:
            fieldnames = list(import_puzzles.SOURCE_FIELDS)

            def __iter__(self):
                yield from self.rows
                raise AssertionError("Importer continued reading after reaching its count.")

        reader = Reader()
        reader.rows = self.balancedRows()
        selected, _ = import_puzzles.selectRows(reader, 4)
        self.assertEqual(len(selected), 4)

    def testCompressedLocalSource(self):
        try:
            from compression import zstd
        except ImportError:
            self.skipTest("Python standard-library zstd is not installed.")
        source = self.root / "source.csv.zst"
        source.write_bytes(zstd.compress(self.fixture(self.balancedRows()).encode("utf-8")))
        import_puzzles.importPuzzles(source, self.output, 4)
        self.assertEqual(len(puzzles.loadPuzzles(self.output)), 4)

    def testCompressedNonseekableNetworkStream(self):
        try:
            from compression import zstd
        except ImportError:
            self.skipTest("Python standard-library zstd is not installed.")

        class NetworkBytes(io.BytesIO):
            def seekable(self):
                return False

            def seek(self, *args):
                raise io.UnsupportedOperation("network response is not seekable")

        compressed = zstd.compress(self.fixture(self.balancedRows()).encode("utf-8"))
        with patch("autochess.importers.import_puzzles.urlopen", return_value=NetworkBytes(compressed)) as request:
            import_puzzles.importPuzzles(import_puzzles.LICHESS_URL, self.output, 4)
        request.assert_called_once_with(import_puzzles.LICHESS_URL, timeout=60)
        self.assertEqual(len(puzzles.loadPuzzles(self.output)), 4)

    def testInsufficientSourceNeverOverwritesExistingCollection(self):
        source = self.root / "source.csv"
        source.write_text(self.fixture([self.row("only", 900)]), encoding="utf-8")
        self.output.write_text("existing collection", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Not enough qualifying puzzles"):
            import_puzzles.importPuzzles(source, self.output, 4)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "existing collection")

    def testInvalidSourceHeadersRejected(self):
        source = self.root / "bad.csv"
        source.write_text("value,other\n1,2\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            import_puzzles.importPuzzles(source, self.output, 4)
        self.assertFalse(self.output.exists())

    def testLoadRejectsIllegalSolutionLine(self):
        row = self.row("bad", 900)
        row["Moves"] = "g2g4 d8d3"
        bad = {key: row[key] for key in ("PuzzleId", "FEN", "Moves", "Rating", "Themes")}
        bad.update(Difficulty="beginner", Source="Lichess")
        import_puzzles.writeCollection([bad], self.output)
        with self.assertRaisesRegex(ValueError, "Illegal move"):
            puzzles.loadPuzzles(self.output)


if __name__ == "__main__":
    unittest.main()

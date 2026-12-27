import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from autochess.importers import import_openings
from autochess.training import openings


class OpeningImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.output = self.root / "openings.tsv"
        self.rows = {
            "a.tsv": [("A10", "English Opening", "1. c4")],
            "b.tsv": [("B20", "Sicilian Defense", "1. e4 c5")],
            "c.tsv": [("C50", "Italian Game", "1. e4 e5 2. Nf3 Nc6 3. Bc4")],
            "d.tsv": [("D06", "Queen's Gambit", "1. d4 d5 2. c4")],
            "e.tsv": [("E20", "Nimzo-Indian Defense", "1. d4 Nf6 2. c4 e6 3. Nc3 Bb4")],
        }

    def fixture(self, rows):
        output = io.StringIO(newline="")
        writer = csv.writer(output, delimiter="\t")
        writer.writerow(openings.OPENING_FIELDS)
        writer.writerows(rows)
        return output.getvalue()

    def writeVolumes(self):
        for filename, rows in self.rows.items():
            (self.root / filename).write_text(self.fixture(rows), encoding="utf-8")

    def testAllFiveVolumesImportedAndSearchable(self):
        self.writeVolumes()
        count, volumes = import_openings.importOpenings(self.root, self.output)
        self.assertEqual(count, 5)
        self.assertEqual(volumes, dict.fromkeys(import_openings.VOLUMES, 1))
        collection = openings.loadOpenings(self.output)
        self.assertEqual(len(collection), 5)
        self.assertEqual(openings.searchOpenings(collection, "sicilian")[0].eco, "B20")

    def testExactDuplicatesRemovedButAlternateOrdersPreserved(self):
        self.rows["a.tsv"] = [("A10", "Test Opening", "1. c4 e5 2. Nf3 Nf6"),
                              ("A10", "Test Opening", "1. c4 e5 2. Nf3 Nf6"),
                              ("A10", "Test Opening", "1. Nf3 Nf6 2. c4 e5")]
        self.writeVolumes()
        count, volumes = import_openings.importOpenings(self.root, self.output)
        self.assertEqual(count, 6)
        self.assertEqual(volumes["a.tsv"], 2)
        self.assertEqual(len(openings.searchOpenings(openings.loadOpenings(self.output), "test opening")), 2)

    def testNetworkSourcesAreReadInFiveVolumes(self):
        def response(url, timeout):
            filename = url.rsplit("/", 1)[-1]
            return io.BytesIO(self.fixture(self.rows[filename]).encode("utf-8"))

        with patch("autochess.importers.import_openings.urlopen", side_effect=response) as request:
            count, _ = import_openings.importOpenings(output=self.output)
        self.assertEqual(count, 5)
        self.assertEqual(request.call_count, 5)
        self.assertEqual([call.args[0] for call in request.call_args_list],
                         [import_openings.LICHESS_BASE + name for name in import_openings.VOLUMES])

    def testMissingVolumeDoesNotOverwriteExistingCatalogue(self):
        del self.rows["e.tsv"]
        self.writeVolumes()
        self.output.write_text("existing catalogue")
        with self.assertRaises(FileNotFoundError):
            import_openings.importOpenings(self.root, self.output)
        self.assertEqual(self.output.read_text(), "existing catalogue")

    def testInvalidLineDoesNotOverwriteExistingCatalogue(self):
        self.rows["e.tsv"] = [("E20", "Broken", "1. d4 Nf6 bogus")]
        self.writeVolumes()
        self.output.write_text("existing catalogue")
        with self.assertRaisesRegex(ValueError, "row 2"):
            import_openings.importOpenings(self.root, self.output)
        self.assertEqual(self.output.read_text(), "existing catalogue")

    def testWrongVolumeIsRejected(self):
        self.rows["e.tsv"] = [("B20", "Sicilian Defense", "1. e4 c5")]
        self.writeVolumes()
        with self.assertRaisesRegex(ValueError, "Unexpected ECO"):
            import_openings.importOpenings(self.root, self.output)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()

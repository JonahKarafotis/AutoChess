"""Regression checks for package layout and the stable root launchers."""

import importlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from autochess import paths
from autochess.ai import engine
from autochess.storage import game_history
from autochess.training import openings, puzzles


class ProjectLayoutTests(unittest.TestCase):
    def testRepositoryPathsRemainAtRoot(self):
        root = Path(__file__).resolve().parents[1]
        self.assertEqual(paths.PROJECT_ROOT, root)
        self.assertEqual(paths.DATA_DIRECTORY, root / "data")
        self.assertEqual(game_history.GAMES_DIRECTORY, root / "games")
        self.assertEqual(puzzles.PUZZLES_PATH, root / "data" / "puzzles.csv")
        self.assertEqual(puzzles.PROGRESS_PATH, root / "data" / "puzzle_progress.json")
        self.assertEqual(openings.OPENINGS_PATH, root / "data" / "openings.tsv")
        self.assertEqual(openings.PROGRESS_PATH, root / "data" / "opening_progress.json")
        self.assertEqual(engine.STOCKFISH_PATH, root / "engines" / "stockfish" /
                         "stockfish" / "stockfish-windows-x86-64-universal.exe")
        self.assertTrue(puzzles.STARTER_PATH.is_file())
        self.assertTrue(openings.STARTER_PATH.is_file())

    def testRootLaunchersDelegateToPackage(self):
        for name, module in {
            "main": "autochess.ui.cli",
            "gui": "autochess.ui.desktop",
            "import_puzzles": "autochess.importers.import_puzzles",
            "import_openings": "autochess.importers.import_openings",
        }.items():
            with self.subTest(launcher=name):
                self.assertIs(importlib.import_module(name).main,
                              importlib.import_module(module).main)

    def runLauncher(self, script, *args, inputText=None):
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(
                [sys.executable, str(paths.PROJECT_ROOT / script), *args],
                cwd=directory, input=inputText, capture_output=True,
                encoding="utf-8", timeout=15,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def testCliLaunchesFromDifferentWorkingDirectory(self):
        output = self.runLauncher("main.py", inputText="5\n")
        self.assertIn("AutoChess", output)
        self.assertIn("Opening practice", output)

    def testImporterLaunchersFromDifferentWorkingDirectory(self):
        for script, option in (("import_puzzles.py", "--count"),
                               ("import_openings.py", "--source-dir")):
            with self.subTest(script=script):
                self.assertIn(option, self.runLauncher(script, "--help"))


if __name__ == "__main__":
    unittest.main()

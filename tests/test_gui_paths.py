import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from polarsteps_to_geo.gui.app import _example_folder, _local_file_path


FIXTURE_PATH = Path("tests") / "fixtures" / "polarsteps" / "locations.json"


class ExampleFolderTests(unittest.TestCase):
    def test_source_build_uses_project_examples_folder(self):
        self.assertEqual(_example_folder(), Path.cwd() / "examples")

    def test_compiled_build_uses_bundled_examples_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            bundled = Path(temp)
            examples = bundled / "examples"
            examples.mkdir()
            with patch.object(sys, "_MEIPASS", str(bundled), create=True):
                self.assertEqual(_example_folder(), examples)


@unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 is optional")
class GuiPathTests(unittest.TestCase):
    def test_file_url_round_trips_relative_fixture_path(self):
        from PySide6.QtCore import QUrl

        self.assertTrue(FIXTURE_PATH.is_file())
        source = QUrl.fromLocalFile(FIXTURE_PATH.as_posix()).toString()
        self.assertEqual(_local_file_path(source), FIXTURE_PATH.as_posix())

    def test_existing_relative_path_is_unchanged(self):
        source = FIXTURE_PATH.as_posix()
        self.assertEqual(_local_file_path(source), source)


if __name__ == "__main__":
    unittest.main()

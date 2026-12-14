from pathlib import Path
import importlib.util
import unittest
from xml.etree import ElementTree


FORM_PATH = Path(__file__).parents[1] / "polarsteps_to_geo" / "gui" / "main.ui"


class GuiFormTests(unittest.TestCase):
    def test_designer_form_contains_widgets_used_by_application(self):
        root = ElementTree.parse(FORM_PATH).getroot()
        self.assertEqual(root.findtext("class"), "MainWindow")
        self.assertEqual(root.find("widget").get("class"), "QMainWindow")
        widget_names = {
            widget.get("name")
            for widget in root.iter("widget")
        }
        self.assertTrue(
            {
                "importButton",
                "trackList",
                "nameField",
                "renameButton",
                "deleteButton",
                "rangeStart",
                "rangeEnd",
                "excludeButton",
                "restorePointsButton",
                "exportButton",
                "lineColorButton",
                "pointDisplayCheckBox",
                "pointColorButton",
                "pointSizeSpinBox",
                "fitTrackButton",
                "mapCheckBox",
                "mapAttribution",
                "plotPlaceholder",
                "statusLabel",
            }.issubset(widget_names)
        )

    @unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 is optional")
    def test_form_loads_with_qt_ui_loader(self):
        from PySide6.QtUiTools import QUiLoader
        from PySide6.QtWidgets import (
            QApplication,
            QCheckBox,
            QLabel,
            QSpinBox,
        )

        application = QApplication.instance() or QApplication([])
        window = QUiLoader().load(str(FORM_PATH))
        self.assertIsNotNone(window)
        self.assertEqual(window.windowTitle(), "Polarsteps to Geo")
        self.assertFalse(window.findChild(QCheckBox, "mapCheckBox").isChecked())
        self.assertFalse(
            window.findChild(QCheckBox, "pointDisplayCheckBox").isChecked()
        )
        self.assertEqual(window.findChild(QSpinBox, "pointSizeSpinBox").value(), 6)
        self.assertTrue(window.findChild(QLabel, "mapAttribution").openExternalLinks())
        window.close()
        del application


if __name__ == "__main__":
    unittest.main()

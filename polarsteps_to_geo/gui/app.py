"""Qt Widgets application entry point; PySide6 is an optional dependency."""
from pathlib import Path
import sqlite3
import sys

from ..services import (
    build_segments,
    delete_track,
    exclude_point_range,
    export_track,
    import_track,
    rename_track,
)
from ..storage import Storage


def _project_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    for candidate in Path(__file__).resolve().parents:
        if (candidate / "pyproject.toml").is_file():
            return candidate
    return Path.cwd()


def _local_file_path(value: str) -> str:
    from PySide6.QtCore import QUrl

    url = QUrl(value)
    if url.scheme() != "file":
        return value
    if not url.isLocalFile():
        raise ValueError(f"Expected a local file URL, got '{value}'.")
    return url.toLocalFile()


def main() -> int:
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QColor, QIntValidator, QPainter, QPainterPath, QPen
        from PySide6.QtWidgets import (
            QApplication,
            QColorDialog,
            QFileDialog,
            QLabel,
            QListWidget,
            QLineEdit,
            QMainWindow,
            QMessageBox,
            QPushButton,
            QWidget,
        )
        from PySide6.QtUiTools import QUiLoader
    except ImportError:
        print(
            "The GUI requires PySide6. Install it with: pip install '.[gui]'",
            file=sys.stderr,
        )
        return 1

    class TrackPlot(QWidget):
        def __init__(self, parent=None):
            super().__init__(parent)
            self._segments = ()
            self._track_color = QColor(Qt.GlobalColor.darkBlue)
            self.setMinimumSize(320, 240)

        def set_segments(self, segments):
            self._segments = segments
            self.update()

        def track_color(self):
            return self._track_color

        def set_track_color(self, color):
            self._track_color = color
            self.update()

        def paintEvent(self, event):
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.fillRect(self.rect(), Qt.GlobalColor.white)

            plot = self.rect().adjusted(24, 24, -24, -24)
            grid_pen = QPen(Qt.GlobalColor.lightGray)
            grid_pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(grid_pen)
            for index in range(1, 5):
                x = plot.left() + plot.width() * index / 5
                y = plot.top() + plot.height() * index / 5
                painter.drawLine(round(x), plot.top(), round(x), plot.bottom())
                painter.drawLine(plot.left(), round(y), plot.right(), round(y))

            points = [point for segment in self._segments for point in segment.points]
            if not points:
                return

            min_lon = min(point.lon for point in points)
            max_lon = max(point.lon for point in points)
            min_lat = min(point.lat for point in points)
            max_lat = max(point.lat for point in points)
            lon_span = max(max_lon - min_lon, 0.000001)
            lat_span = max(max_lat - min_lat, 0.000001)

            def position(point):
                x = plot.left() + (point.lon - min_lon) / lon_span * plot.width()
                y = plot.bottom() - (point.lat - min_lat) / lat_span * plot.height()
                return round(x), round(y)

            track_pen = QPen(self._track_color, 2)
            painter.setPen(track_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for segment in self._segments:
                if not segment.points:
                    continue
                path = QPainterPath()
                path.moveTo(*position(segment.points[0]))
                for point in segment.points[1:]:
                    path.lineTo(*position(point))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(path)
                if len(segment.points) == 1:
                    x, y = position(segment.points[0])
                    painter.setBrush(self._track_color)
                    painter.drawEllipse(x - 3, y - 3, 6, 6)

    class Controller:
        def __init__(self, storage: Storage, window: QMainWindow):
            self.storage = storage
            self.window = window
            self.selected_id = None
            self.track_list = window.findChild(QListWidget, "trackList")
            self.name_field = window.findChild(QLineEdit, "nameField")
            self.range_start = window.findChild(QLineEdit, "rangeStart")
            self.range_end = window.findChild(QLineEdit, "rangeEnd")
            self.status_label = window.findChild(QLabel, "statusLabel")
            self.plot = window.findChild(TrackPlot, "trackPlot")

            self.track_list.currentItemChanged.connect(self._select_track)
            window.findChild(QPushButton, "importButton").clicked.connect(
                self._import_file
            )
            window.findChild(QPushButton, "renameButton").clicked.connect(
                self._rename_selected
            )
            window.findChild(QPushButton, "deleteButton").clicked.connect(
                self._delete_selected
            )
            window.findChild(QPushButton, "excludeButton").clicked.connect(
                self._exclude_range
            )
            window.findChild(QPushButton, "exportButton").clicked.connect(
                self._export_selected
            )
            window.findChild(QPushButton, "lineColorButton").clicked.connect(
                self._choose_line_color
            )
            self.refresh_tracks()
            self._set_status(
                "Import a Polarsteps locations.json file to get started."
            )

        def _set_status(self, message):
            self.status_label.setText(
                message + "  |  Point ranges use the original chronological order."
            )

        def _selected_track(self):
            if self.selected_id is None:
                return None
            return self.storage.load_track(self.selected_id)

        def refresh_tracks(self):
            selected_id = self.selected_id
            self.track_list.clear()
            selected_item = None
            for track in self.storage.list_tracks():
                self.track_list.addItem(
                    f"{track.name or 'Unnamed track'} ({track.point_count})"
                )
                row = self.track_list.count() - 1
                list_item = self.track_list.item(row)
                list_item.setData(Qt.ItemDataRole.UserRole, track.id)
                if track.id == selected_id:
                    selected_item = list_item
            self.selected_id = selected_id
            self.track_list.setCurrentItem(selected_item)
            if selected_item is None:
                self.selected_id = None
                self.name_field.clear()
                self.plot.set_segments(())
            else:
                self._show_selected_track()

        def _select_track(self, current, previous):
            self.selected_id = (
                current.data(Qt.ItemDataRole.UserRole) if current else None
            )
            self._show_selected_track()

        def _show_selected_track(self):
            track = self._selected_track()
            self.name_field.setText(track.name or "" if track else "")
            self.plot.set_segments(build_segments(track) if track else ())

        def _choose_line_color(self):
            color = QColorDialog.getColor(
                self.plot.track_color(), self.window, "Choose track line color"
            )
            if color.isValid():
                self.plot.set_track_color(color)

        def _import_file(self):
            source, _ = QFileDialog.getOpenFileName(
                self.window,
                "Import Polarsteps locations JSON",
                "",
                "JSON files (*.json);;All files (*)",
            )
            if not source:
                return
            try:
                track = import_track(self.storage, source)
                self.selected_id = track.id
                self.refresh_tracks()
                self._set_status(f"Imported {len(track.points)} points.")
            except (OSError, ValueError, sqlite3.Error) as exc:
                self._set_status(f"Import failed: {exc}")

        def _rename_selected(self):
            if self.selected_id is None:
                self._set_status("Select a track first.")
                return
            try:
                rename_track(
                    self.storage, self.selected_id, self.name_field.text() or None
                )
                self.refresh_tracks()
                self._set_status("Track renamed.")
            except (OSError, ValueError, sqlite3.Error) as exc:
                self._set_status(f"Rename failed: {exc}")

        def _delete_selected(self):
            if self.selected_id is None:
                self._set_status("Select a track first.")
                return
            track = self._selected_track()
            if track is None:
                self._set_status("The selected track no longer exists.")
                self.selected_id = None
                self.refresh_tracks()
                return
            answer = QMessageBox.question(
                self.window,
                "Delete track",
                f"Delete '{track.name or 'Unnamed track'}'?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            try:
                delete_track(self.storage, self.selected_id)
                self.selected_id = None
                self.refresh_tracks()
                self._set_status("Track deleted.")
            except (OSError, ValueError, sqlite3.Error) as exc:
                self._set_status(f"Delete failed: {exc}")

        def _exclude_range(self):
            if self.selected_id is None:
                self._set_status("Select a track first.")
                return
            start = int(self.range_start.text())
            end = int(self.range_end.text())
            try:
                exclude_point_range(self.storage, self.selected_id, start, end)
                self.refresh_tracks()
                self._set_status(f"Excluded points {start} through {end}.")
            except (OSError, ValueError, sqlite3.Error) as exc:
                self._set_status(f"Exclude failed: {exc}")

        def _export_selected(self):
            if self.selected_id is None:
                self._set_status("Select a track first.")
                return
            dialog = QFileDialog(self.window, "Export track as GPX")
            dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
            dialog.setNameFilter("GPX files (*.gpx)")
            dialog.setDefaultSuffix("gpx")
            if not dialog.exec():
                return
            selected_files = dialog.selectedFiles()
            if not selected_files:
                return
            destination = selected_files[0]
            try:
                path, count = export_track(
                    self.storage, self.selected_id, _local_file_path(destination)
                )
                self._set_status(f"Exported {count} points to {path}.")
            except (OSError, ValueError, sqlite3.Error) as exc:
                self._set_status(f"Export failed: {exc}")

    app = QApplication(sys.argv)
    database_path = _project_root() / "database" / "tracks.sqlite3"
    storage = Storage(database_path)
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    ui_path = root / "polarsteps_to_geo" / "gui" / "main.ui"
    if not ui_path.is_file():
        ui_path = Path(__file__).with_name("main.ui")
    loader = QUiLoader()
    window = loader.load(str(ui_path))
    if window is None:
        print(
            f"Could not load GUI form '{ui_path}': {loader.errorString()}",
            file=sys.stderr,
        )
        return 1
    plot_placeholder = window.findChild(QWidget, "plotPlaceholder")
    plot_layout = plot_placeholder.parentWidget().layout()
    plot_index = plot_layout.indexOf(plot_placeholder)
    plot = TrackPlot(plot_placeholder.parentWidget())
    plot.setObjectName("trackPlot")
    plot_layout.insertWidget(plot_index, plot)
    plot_placeholder.hide()
    plot_placeholder.deleteLater()

    start = window.findChild(QLineEdit, "rangeStart")
    end = window.findChild(QLineEdit, "rangeEnd")
    start.setValidator(QIntValidator(0, 2147483647, start))
    end.setValidator(QIntValidator(0, 2147483647, end))
    window.findChild(QPushButton, "excludeButton").setEnabled(False)
    start.textChanged.connect(
        lambda: window.findChild(QPushButton, "excludeButton").setEnabled(
            start.hasAcceptableInput() and end.hasAcceptableInput()
        )
    )
    end.textChanged.connect(
        lambda: window.findChild(QPushButton, "excludeButton").setEnabled(
            start.hasAcceptableInput() and end.hasAcceptableInput()
        )
    )
    controller = Controller(storage, window)
    window.show()
    return app.exec()

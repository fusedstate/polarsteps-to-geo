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
    restore_excluded_points,
)
from ..storage import Storage


def _project_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    for candidate in Path(__file__).resolve().parents:
        if (candidate / "pyproject.toml").is_file():
            return candidate
    return Path.cwd()


def _example_folder() -> Path:
    bundled = getattr(sys, "_MEIPASS", None)
    if bundled:
        candidate = Path(bundled) / "examples"
        if candidate.is_dir():
            return candidate
    candidate = _project_root() / "examples"
    if candidate.is_dir():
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
        from PySide6.QtCore import QPointF, QRectF, Qt, QUrl
        from PySide6.QtGui import (
            QColor,
            QIntValidator,
            QPainter,
            QPainterPath,
            QPen,
            QPixmap,
        )
        from PySide6.QtNetwork import (
            QNetworkAccessManager,
            QNetworkReply,
            QNetworkRequest,
        )
        from PySide6.QtWidgets import (
            QApplication,
            QCheckBox,
            QColorDialog,
            QFileDialog,
            QLabel,
            QListWidget,
            QLineEdit,
            QMainWindow,
            QMessageBox,
            QPushButton,
            QSpinBox,
            QSizePolicy,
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
            self._points_color = QColor(Qt.GlobalColor.red)
            self._points_visible = False
            self._point_size = 6
            self._map_enabled = False
            self._tiles = {}
            self._pending_tiles = set()
            self._failed_tiles = set()
            self._map_error = False
            self._zoom = 1.0
            self._pan_offset = QPointF()
            self._drag_position = None
            self._network_manager = QNetworkAccessManager(self)
            self._network_manager.finished.connect(self._tile_received)
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.setToolTip("Scroll to zoom; drag to pan.")
            self.setMinimumSize(320, 240)

        def set_segments(self, segments):
            self._segments = segments
            self.reset_view()

        def reset_view(self):
            self._zoom = 1.0
            self._pan_offset = QPointF()
            self.update()

        def set_map_enabled(self, enabled):
            self._map_enabled = enabled
            self.update()

        def track_color(self):
            return self._track_color

        def set_track_color(self, color):
            self._track_color = color
            self.update()

        def point_color(self):
            return self._points_color

        def set_point_color(self, color):
            self._points_color = color
            self.update()

        def set_points_visible(self, visible):
            self._points_visible = visible
            self.update()

        def set_point_size(self, size):
            self._point_size = size
            self.update()

        def paintEvent(self, event):
            painter = QPainter(self)
            try:
                self._paint_track(painter)
            finally:
                painter.end()

        def _paint_track(self, painter):
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.fillRect(self.rect(), Qt.GlobalColor.white)

            plot = self.rect().adjusted(24, 24, -24, -24)
            points = [point for segment in self._segments for point in segment.points]
            if self._map_enabled and points:
                map_view = self._map_view(plot, points)
                self._draw_map(painter, plot, map_view)
            else:
                map_view = None
                grid_pen = QPen(Qt.GlobalColor.lightGray)
                grid_pen.setStyle(Qt.PenStyle.DashLine)
                painter.setPen(grid_pen)
                for index in range(1, 5):
                    x = plot.left() + plot.width() * index / 5
                    y = plot.top() + plot.height() * index / 5
                    painter.drawLine(round(x), plot.top(), round(x), plot.bottom())
                    painter.drawLine(plot.left(), round(y), plot.right(), round(y))

            if not points:
                return

            if map_view is None:
                min_lon = min(point.lon for point in points)
                max_lon = max(point.lon for point in points)
                min_lat = min(point.lat for point in points)
                max_lat = max(point.lat for point in points)
                lon_span = max(max_lon - min_lon, 0.000001)
                lat_span = max(max_lat - min_lat, 0.000001)
                scale = min(
                    plot.width() / lon_span,
                    plot.height() / lat_span,
                )
                center_lon = (min_lon + max_lon) / 2
                center_lat = (min_lat + max_lat) / 2

                def position(point):
                    x = plot.center().x() + (point.lon - center_lon) * scale
                    y = plot.center().y() - (point.lat - center_lat) * scale
                    return self._transform_position(plot, x, y)
            else:
                center_x, center_y, world_size, scale = map_view

                def position(point):
                    x, y = self._project(point, world_size)
                    return self._transform_position(
                        plot,
                        plot.center().x() + (x - center_x) * scale,
                        plot.center().y() + (y - center_y) * scale,
                        apply_zoom=False,
                    )

            track_pen = QPen(self._track_color, 2)
            painter.setPen(track_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.save()
            try:
                painter.setClipRect(plot)
                for segment in self._segments:
                    if not segment.points:
                        continue
                    path = QPainterPath()
                    path.moveTo(*position(segment.points[0]))
                    for point in segment.points[1:]:
                        path.lineTo(*position(point))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawPath(path)
                    if len(segment.points) == 1 and not self._points_visible:
                        x, y = position(segment.points[0])
                        painter.setBrush(self._track_color)
                        painter.drawEllipse(x - 3, y - 3, 6, 6)
                if self._points_visible:
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(self._points_color)
                    radius = self._point_size / 2
                    for point in points:
                        x, y = position(point)
                        painter.drawEllipse(QPointF(x, y), radius, radius)
            finally:
                painter.restore()

        def _transform_position(self, plot, x, y, apply_zoom=True):
            center = plot.center()
            zoom = self._zoom if apply_zoom else 1
            return (
                round(
                    center.x() + (x - center.x()) * zoom + self._pan_offset.x()
                ),
                round(
                    center.y() + (y - center.y()) * zoom + self._pan_offset.y()
                ),
            )

        def wheelEvent(self, event):
            delta = event.angleDelta().y()
            if not delta:
                delta = event.pixelDelta().y()
            if not delta:
                event.ignore()
                return

            old_zoom = self._zoom
            new_zoom = max(0.25, min(64.0, old_zoom * 1.2 ** (delta / 120)))
            if new_zoom == old_zoom:
                event.accept()
                return

            cursor = event.position()
            center = QPointF(self.width() / 2, self.height() / 2)
            unscaled_offset = (cursor - center - self._pan_offset) / old_zoom
            self._zoom = new_zoom
            self._pan_offset = cursor - center - unscaled_offset * new_zoom
            self.update()
            event.accept()

        def mousePressEvent(self, event):
            if event.button() == Qt.MouseButton.LeftButton:
                self._drag_position = event.position()
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                event.accept()
                return
            super().mousePressEvent(event)

        def mouseMoveEvent(self, event):
            if (
                self._drag_position is not None
                and event.buttons() & Qt.MouseButton.LeftButton
            ):
                delta = event.position() - self._drag_position
                self._pan_offset += delta
                self._drag_position = event.position()
                self.update()
                event.accept()
                return
            super().mouseMoveEvent(event)

        def mouseReleaseEvent(self, event):
            if event.button() == Qt.MouseButton.LeftButton:
                self._drag_position = None
                self.setCursor(Qt.CursorShape.OpenHandCursor)
                event.accept()
                return
            super().mouseReleaseEvent(event)

        @staticmethod
        def _project(point, world_size):
            import math

            latitude = max(-85.05112878, min(85.05112878, point.lat))
            x = (point.lon + 180) / 360 * world_size
            y = (
                0.5
                - math.asinh(math.tan(math.radians(latitude)))
                / (2 * math.pi)
            ) * world_size
            return x, y

        def _map_view(self, plot, points):
            import math

            normalized = [
                (
                    (point.lon + 180) / 360,
                    0.5
                    - math.asinh(
                        math.tan(
                            math.radians(
                                max(-85.05112878, min(85.05112878, point.lat))
                            )
                        )
                    )
                    / (2 * math.pi),
                )
                for point in points
            ]
            min_x = min(point[0] for point in normalized)
            max_x = max(point[0] for point in normalized)
            min_y = min(point[1] for point in normalized)
            max_y = max(point[1] for point in normalized)
            span_x = max(max_x - min_x, 0.000001)
            span_y = max(max_y - min_y, 0.000001)
            zoom_fit = min(
                plot.width() / (span_x * 256),
                plot.height() / (span_y * 256),
            )
            fit_zoom = max(0, min(19, math.floor(math.log2(zoom_fit))))
            zoom = max(0, min(19, math.floor(math.log2(zoom_fit * self._zoom))))
            world_size = 256 * 2**zoom
            center_x = (min_x + max_x) / 2 * world_size
            center_y = (min_y + max_y) / 2 * world_size
            fit_world_size = 256 * 2**fit_zoom
            fit_scale = min(
                plot.width() / (span_x * fit_world_size),
                plot.height() / (span_y * fit_world_size),
            )
            scale = fit_scale * self._zoom * fit_world_size / world_size
            return center_x, center_y, world_size, scale

        def _draw_map(self, painter, plot, map_view):
            import math

            center_x, center_y, world_size, scale = map_view
            tile_count = round(world_size / 256)
            center_x -= self._pan_offset.x() / scale
            center_y -= self._pan_offset.y() / scale
            half_width = plot.width() / (2 * scale)
            half_height = plot.height() / (2 * scale)
            first_x = math.floor((center_x - half_width) / 256)
            last_x = math.floor((center_x + half_width) / 256)
            first_y = max(0, math.floor((center_y - half_height) / 256))
            last_y = min(
                tile_count - 1,
                math.floor((center_y + half_height) / 256),
            )

            painter.save()
            try:
                painter.setClipRect(plot)
                for tile_x in range(first_x, last_x + 1):
                    for tile_y in range(first_y, last_y + 1):
                        wrapped_x = tile_x % tile_count
                        tile_key = (
                            tile_count.bit_length() - 1,
                            wrapped_x,
                            tile_y,
                        )
                        left = (
                            plot.center().x()
                            + (tile_x * 256 - center_x) * scale
                        )
                        top = (
                            plot.center().y()
                            + (tile_y * 256 - center_y) * scale
                        )
                        target = (
                            left,
                            top,
                            256 * scale,
                            256 * scale,
                        )
                        pixmap = self._tiles.get(tile_key)
                        if pixmap is not None:
                            painter.drawPixmap(
                                QRectF(*target), pixmap, QRectF(pixmap.rect())
                            )
                        elif tile_key not in self._pending_tiles | self._failed_tiles:
                            self._request_tile(tile_key)
            finally:
                painter.restore()

            if self._map_error:
                painter.setPen(Qt.GlobalColor.darkRed)
                painter.drawText(
                    plot.adjusted(8, 8, -8, -8),
                    Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft,
                    "Some OpenStreetMap tiles could not be loaded.",
                )

        def _request_tile(self, tile_key):
            zoom, tile_x, tile_y = tile_key
            request = QNetworkRequest(
                QUrl(f"https://tile.openstreetmap.org/{zoom}/{tile_x}/{tile_y}.png")
            )
            request.setRawHeader(
                b"User-Agent", b"polarsteps-to-geo/0.2.1 (OpenStreetMap map view)"
            )
            self._pending_tiles.add(tile_key)
            reply = self._network_manager.get(request)
            reply.setProperty("tile_key", f"{zoom}/{tile_x}/{tile_y}")

        def _tile_received(self, reply):
            key = tuple(int(value) for value in reply.property("tile_key").split("/"))
            self._pending_tiles.discard(key)
            if reply.error() == QNetworkReply.NetworkError.NoError:
                pixmap = QPixmap()
                if pixmap.loadFromData(reply.readAll()):
                    self._tiles[key] = pixmap
                    if len(self._tiles) > 128:
                        oldest = next(iter(self._tiles))
                        del self._tiles[oldest]
                else:
                    self._failed_tiles.add(key)
                    self._map_error = True
            else:
                self._failed_tiles.add(key)
                self._map_error = True
            reply.deleteLater()
            self.update()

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
            self.map_checkbox = window.findChild(QCheckBox, "mapCheckBox")
            self.points_checkbox = window.findChild(
                QCheckBox, "pointDisplayCheckBox"
            )
            self.map_attribution = window.findChild(QLabel, "mapAttribution")

            self.track_list.currentItemChanged.connect(self._select_track)
            self.map_checkbox.toggled.connect(self._toggle_map)
            self.points_checkbox.toggled.connect(self.plot.set_points_visible)
            window.findChild(QSpinBox, "pointSizeSpinBox").valueChanged.connect(
                self.plot.set_point_size
            )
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
            window.findChild(QPushButton, "restorePointsButton").clicked.connect(
                self._restore_points
            )
            window.findChild(QPushButton, "exportButton").clicked.connect(
                self._export_selected
            )
            window.findChild(QPushButton, "lineColorButton").clicked.connect(
                self._choose_line_color
            )
            window.findChild(QPushButton, "pointColorButton").clicked.connect(
                self._choose_point_color
            )
            window.findChild(QPushButton, "fitTrackButton").clicked.connect(
                self.plot.reset_view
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

        def _choose_point_color(self):
            color = QColorDialog.getColor(
                self.plot.point_color(), self.window, "Choose data point color"
            )
            if color.isValid():
                self.plot.set_point_color(color)

        def _toggle_map(self, enabled):
            self.plot.set_map_enabled(enabled)
            self.map_attribution.setVisible(enabled)

        def _import_file(self):
            source, _ = QFileDialog.getOpenFileName(
                self.window,
                "Import Polarsteps locations JSON",
                str(_example_folder()),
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

        def _restore_points(self):
            if self.selected_id is None:
                self._set_status("Select a track first.")
                return
            try:
                restored = restore_excluded_points(self.storage, self.selected_id)
                self.refresh_tracks()
                if restored:
                    self._set_status(f"Restored {restored} excluded points.")
                else:
                    self._set_status("There are no excluded points to restore.")
            except (OSError, ValueError, sqlite3.Error) as exc:
                self._set_status(f"Restore failed: {exc}")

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
    plot.setSizePolicy(
        QSizePolicy.Policy.Expanding,
        QSizePolicy.Policy.Expanding,
    )
    plot_layout.insertWidget(plot_index, plot, 1)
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
    screen = window.screen() or app.primaryScreen()
    if screen is not None:
        available = screen.availableGeometry()
        frame = window.frameGeometry()
        geometry = window.geometry()
        left_margin = geometry.x() - frame.x()
        top_margin = geometry.y() - frame.y()
        right_margin = frame.right() - geometry.right()
        bottom_margin = frame.bottom() - geometry.bottom()
        width = min(
            window.width(),
            available.width() - left_margin - right_margin,
        )
        height = max(
            window.minimumHeight(),
            available.height() - top_margin - bottom_margin,
        )
        x = available.x() + left_margin + max(
            0, (available.width() - width - left_margin - right_margin) // 2
        )
        y = available.y() + top_margin
        window.setGeometry(x, y, width, height)
    return app.exec()

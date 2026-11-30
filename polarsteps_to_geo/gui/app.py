"""Qt Quick application entry point; PySide6 is an optional dependency."""
from pathlib import Path
import sqlite3
import sys

from ..services import exclude_point_range, export_track, import_track, rename_track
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
        from PySide6.QtCore import QObject, Property, QUrl, Signal, Slot
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlApplicationEngine
    except ImportError:
        print(
            "The GUI requires PySide6. Install it with: pip install '.[gui]'",
            file=sys.stderr,
        )
        return 1

    class Controller(QObject):
        changed = Signal()

        def __init__(self, storage: Storage):
            super().__init__()
            self.storage = storage
            self._selected_id: str | None = None
            self._status = "Import a Polarsteps locations.json file to get started."

        def _selected_track(self):
            if self._selected_id is None:
                return None
            return self.storage.load_track(self._selected_id)

        @Property("QVariantList", notify=changed)
        def tracks(self):
            return [
                {
                    "id": item.id,
                    "name": item.name or "Unnamed track",
                    "pointCount": item.point_count,
                }
                for item in self.storage.list_tracks()
            ]

        @Property(str, notify=changed)
        def selectedId(self):
            return self._selected_id or ""

        @Property(str, notify=changed)
        def selectedName(self):
            track = self._selected_track()
            return track.name or "" if track else ""

        @Property(int, notify=changed)
        def selectedPointCount(self):
            track = self._selected_track()
            return len(track.points) if track else 0

        @Property("QVariantList", notify=changed)
        def selectedSegments(self):
            track = self._selected_track()
            if track is None:
                return []
            from ..services import build_segments

            return [
                [{"lat": point.lat, "lon": point.lon} for point in segment.points]
                for segment in build_segments(track)
            ]

        @Property(str, notify=changed)
        def status(self):
            return self._status

        @Slot(str)
        def selectTrack(self, track_id: str):
            self._selected_id = track_id
            self.changed.emit()

        @Slot(str)
        def importFile(self, source: str):
            try:
                track = import_track(self.storage, _local_file_path(source))
                self._selected_id = track.id
                self._status = f"Imported {len(track.points)} points."
            except (OSError, ValueError, sqlite3.Error) as exc:
                self._status = f"Import failed: {exc}"
            self.changed.emit()

        @Slot(str)
        def renameSelected(self, name: str):
            if self._selected_id is None:
                self._status = "Select a track first."
            else:
                try:
                    rename_track(self.storage, self._selected_id, name or None)
                    self._status = "Track renamed."
                except (OSError, ValueError, sqlite3.Error) as exc:
                    self._status = f"Rename failed: {exc}"
            self.changed.emit()

        @Slot(int, int)
        def excludeRange(self, start: int, end: int):
            if self._selected_id is None:
                self._status = "Select a track first."
            else:
                try:
                    exclude_point_range(self.storage, self._selected_id, start, end)
                    self._status = f"Excluded points {start} through {end}."
                except (OSError, ValueError, sqlite3.Error) as exc:
                    self._status = f"Exclude failed: {exc}"
            self.changed.emit()

        @Slot(str)
        def exportSelected(self, destination: str):
            if self._selected_id is None:
                self._status = "Select a track first."
            else:
                try:
                    path, count = export_track(
                        self.storage,
                        self._selected_id,
                        _local_file_path(destination),
                    )
                    self._status = f"Exported {count} points to {path}."
                except (OSError, ValueError, sqlite3.Error) as exc:
                    self._status = f"Export failed: {exc}"
            self.changed.emit()

    app = QGuiApplication(sys.argv)
    database_path = _project_root() / "database" / "tracks.sqlite3"
    storage = Storage(database_path)
    engine = QQmlApplicationEngine()
    controller = Controller(storage)
    engine.rootContext().setContextProperty("controller", controller)
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    qml_path = root / "polarsteps_to_geo" / "gui" / "main.qml"
    if not qml_path.exists():
        qml_path = Path(__file__).with_name("main.qml")
    engine.load(QUrl.fromLocalFile(str(qml_path)))
    if not engine.rootObjects():
        return 1
    return app.exec()

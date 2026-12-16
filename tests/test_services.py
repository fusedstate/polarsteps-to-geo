import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from xml.etree import ElementTree as ET

from polarsteps_to_geo.services import (
    build_segments,
    delete_track,
    exclude_point_range,
    export_track,
    import_track,
    rename_track,
    restore_excluded_points,
)
from polarsteps_to_geo.storage import Storage


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.storage = Storage(self.root / "tracks.sqlite3")
        self.source = self.root / "locations.json"
        self.source.write_text(
            json.dumps(
                {
                    "locations": [
                        {"lat": 52, "lon": 4, "time": 0},
                        {"lat": 53, "lon": 5, "time": 1},
                        {"lat": 54, "lon": 6, "time": 2},
                        {"lat": 55, "lon": 7, "time": 3},
                    ]
                }
            ),
            encoding="utf-8",
        )

    def test_import_persist_exclude_segments_and_export(self):
        track = import_track(self.storage, self.source)
        self.assertEqual(len(self.storage.list_tracks()), 1)
        rename_track(self.storage, track.id, "Trip & return")
        saved = exclude_point_range(self.storage, track.id, 1, 2)

        segments = build_segments(saved)
        self.assertEqual(
            [[point.lat for point in segment.points] for segment in segments],
            [[52.0], [55.0]],
        )

        output = self.root / "trip.gpx"
        path, count = export_track(self.storage, track.id, output)
        self.assertEqual((path, count), (output, 2))
        root = ET.parse(output).getroot()
        namespace = {"g": "http://www.topografix.com/GPX/1/1"}
        self.assertEqual(root.findtext("g:trk/g:name", namespaces=namespace), "Trip & return")
        exported = root.findall("g:trk/g:trkseg", namespace)
        self.assertEqual(len(exported), 2)
        self.assertEqual(
            [segment.find("g:trkpt", namespace).attrib["lat"] for segment in exported],
            ["52.0", "55.0"],
        )

    def test_invalid_exclusion_range_does_not_change_track(self):
        track = import_track(self.storage, self.source)
        with self.assertRaises(ValueError):
            exclude_point_range(self.storage, track.id, 2, 4)
        loaded = self.storage.load_track(track.id)
        if loaded is None:
            self.fail("Track unexpectedly disappeared.")
        self.assertFalse(any(point.excluded for point in loaded.points))

    def test_restore_excluded_points_in_track(self):
        track = import_track(self.storage, self.source)
        exclude_point_range(self.storage, track.id, 1, 2)

        restored = restore_excluded_points(self.storage, track.id)

        self.assertEqual(restored, 2)
        loaded = self.storage.load_track(track.id)
        if loaded is None:
            self.fail("Track unexpectedly disappeared.")
        self.assertFalse(any(point.excluded for point in loaded.points))
        self.assertEqual(
            [
                [point.lat for point in segment.points]
                for segment in build_segments(loaded)
            ],
            [[52.0, 53.0, 54.0, 55.0]],
        )
        self.assertEqual(restore_excluded_points(self.storage, track.id), 0)

    def test_restore_excluded_points_missing_track_fails(self):
        with self.assertRaisesRegex(ValueError, "does not exist"):
            restore_excluded_points(self.storage, "missing")

    def test_track_and_points_survive_storage_reopen(self):
        track = import_track(self.storage, self.source, "Saved")
        reopened = Storage(self.root / "tracks.sqlite3")
        self.assertEqual(reopened.load_track(track.id), track)

    def test_filename_is_track_name_except_locations_json(self):
        custom_source = self.root / "Summer in Italy.json"
        custom_source.write_text(self.source.read_text(encoding="utf-8"), encoding="utf-8")

        default_track = import_track(self.storage, self.source)
        named_track = import_track(self.storage, custom_source)

        self.assertIsNone(default_track.name)
        self.assertEqual(named_track.name, "Summer in Italy")

    def test_delete_track_removes_track_and_its_points(self):
        track = import_track(self.storage, self.source, "To delete")

        delete_track(self.storage, track.id)

        self.assertIsNone(self.storage.load_track(track.id))
        self.assertEqual(self.storage.list_tracks(), [])
        with closing(sqlite3.connect(self.storage.path)) as connection:
            point_count = connection.execute(
                "SELECT COUNT(*) FROM points WHERE track_id = ?", (track.id,)
            ).fetchone()[0]
        self.assertEqual(point_count, 0)

    def test_delete_missing_track_fails(self):
        with self.assertRaisesRegex(ValueError, "does not exist"):
            delete_track(self.storage, "missing")


if __name__ == "__main__":
    unittest.main()

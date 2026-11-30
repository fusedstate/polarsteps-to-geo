import json
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree as ET

from polarsteps_to_geo.services import (
    build_segments,
    exclude_point_range,
    export_track,
    import_track,
    rename_track,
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

    def test_track_and_points_survive_storage_reopen(self):
        track = import_track(self.storage, self.source, "Saved")
        reopened = Storage(self.root / "tracks.sqlite3")
        self.assertEqual(reopened.load_track(track.id), track)


if __name__ == "__main__":
    unittest.main()

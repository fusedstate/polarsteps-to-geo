"""SQLite persistence for tracks and their ordered points."""
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
import sqlite3
from typing import Generator

from .models import Point, Track, TrackSummary


class Storage:
    """Owns the SQLite schema and all database queries."""

    SCHEMA_VERSION = 1

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def _connection(self) -> Generator[sqlite3.Connection, None, None]:
        with closing(sqlite3.connect(self.path)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                yield connection

    def initialize(self) -> None:
        with self._connection() as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > self.SCHEMA_VERSION:
                raise RuntimeError(
                    f"Database schema version {version} is newer than supported "
                    f"version {self.SCHEMA_VERSION}."
                )
            if version == 0:
                connection.executescript(
                    """
                    CREATE TABLE tracks (
                        id TEXT PRIMARY KEY,
                        name TEXT
                    );
                    CREATE TABLE points (
                        track_id TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
                        ordinal INTEGER NOT NULL,
                        lat REAL NOT NULL,
                        lon REAL NOT NULL,
                        time TEXT NOT NULL,
                        excluded INTEGER NOT NULL DEFAULT 0 CHECK (excluded IN (0, 1)),
                        PRIMARY KEY (track_id, ordinal)
                    );
                    """
                )
                connection.execute(f"PRAGMA user_version = {self.SCHEMA_VERSION}")

    def save_track(self, track: Track) -> None:
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO tracks (id, name) VALUES (?, ?)", (track.id, track.name)
            )
            connection.executemany(
                """
                INSERT INTO points (track_id, ordinal, lat, lon, time, excluded)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        track.id,
                        ordinal,
                        point.lat,
                        point.lon,
                        point.time.isoformat(),
                        int(point.excluded),
                    )
                    for ordinal, point in enumerate(track.points)
                ],
            )

    def list_tracks(self) -> list[TrackSummary]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT tracks.id, tracks.name, COUNT(points.ordinal) AS point_count
                FROM tracks LEFT JOIN points ON points.track_id = tracks.id
                GROUP BY tracks.id ORDER BY tracks.rowid
                """
            ).fetchall()
        return [
            TrackSummary(row["id"], row["name"], row["point_count"]) for row in rows
        ]

    def load_track(self, track_id: str) -> Track | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT id, name FROM tracks WHERE id = ?", (track_id,)
            ).fetchone()
            if row is None:
                return None
            points = connection.execute(
                """
                SELECT lat, lon, time, excluded FROM points
                WHERE track_id = ? ORDER BY ordinal
                """,
                (track_id,),
            ).fetchall()
        return Track(
            id=row["id"],
            name=row["name"],
            points=tuple(
                Point(
                    lat=point["lat"],
                    lon=point["lon"],
                    time=datetime.fromisoformat(point["time"]),
                    excluded=bool(point["excluded"]),
                )
                for point in points
            ),
        )

    def rename_track(self, track_id: str, name: str | None) -> None:
        with self._connection() as connection:
            cursor = connection.execute(
                "UPDATE tracks SET name = ? WHERE id = ?", (name, track_id)
            )
            if cursor.rowcount == 0:
                raise ValueError(f"Track '{track_id}' does not exist.")

    def delete_track(self, track_id: str) -> None:
        with self._connection() as connection:
            cursor = connection.execute("DELETE FROM tracks WHERE id = ?", (track_id,))
            if cursor.rowcount == 0:
                raise ValueError(f"Track '{track_id}' does not exist.")

    def exclude_range(self, track_id: str, start: int, end: int) -> None:
        if start < 0 or end < start:
            raise ValueError("Point range must be non-negative and start <= end.")
        with self._connection() as connection:
            bounds = connection.execute(
                "SELECT MIN(ordinal), MAX(ordinal) FROM points WHERE track_id = ?",
                (track_id,),
            ).fetchone()
            if bounds[0] is None:
                exists = connection.execute(
                    "SELECT 1 FROM tracks WHERE id = ?", (track_id,)
                ).fetchone()
                if exists is None:
                    raise ValueError(f"Track '{track_id}' does not exist.")
                raise ValueError("Cannot exclude points from an empty track.")
            if end > bounds[1]:
                raise ValueError(f"Point range ends beyond the last point ({bounds[1]}).")
            connection.execute(
                """
                UPDATE points SET excluded = 1
                WHERE track_id = ? AND ordinal BETWEEN ? AND ?
                """,
                (track_id, start, end),
            )

    def restore_excluded_points(self, track_id: str) -> int:
        with self._connection() as connection:
            cursor = connection.execute(
                """
                UPDATE points SET excluded = 0
                WHERE track_id = ? AND excluded = 1
                """,
                (track_id,),
            )
            if cursor.rowcount == 0:
                exists = connection.execute(
                    "SELECT 1 FROM tracks WHERE id = ?", (track_id,)
                ).fetchone()
                if exists is None:
                    raise ValueError(f"Track '{track_id}' does not exist.")
            return cursor.rowcount

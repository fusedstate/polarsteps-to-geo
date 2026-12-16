"""Application workflows shared by the GUI and other front ends."""
import os
from pathlib import Path
import tempfile
from uuid import uuid4

from .exporters.gpx import write_gpx
from .models import Track, TrackSegment
from .polarsteps_json import read_points, track_name_from_source
from .storage import Storage


def build_segments(track: Track) -> tuple[TrackSegment, ...]:
    """Split included points at every excluded point to preserve visible gaps."""
    segments = []
    current = []
    for point in track.points:
        if point.excluded:
            if current:
                segments.append(TrackSegment(tuple(current)))
                current = []
        else:
            current.append(point)
    if current:
        segments.append(TrackSegment(tuple(current)))
    return tuple(segments)


def import_track(
    storage: Storage, source: str | Path, name: str | None = None
) -> Track:
    track = Track(
        id=str(uuid4()),
        name=name if name is not None else track_name_from_source(source),
        points=tuple(read_points(source)),
    )
    storage.save_track(track)
    return track


def rename_track(storage: Storage, track_id: str, name: str | None) -> None:
    storage.rename_track(track_id, name)


def delete_track(storage: Storage, track_id: str) -> None:
    storage.delete_track(track_id)


def exclude_point_range(
    storage: Storage, track_id: str, start: int, end: int
) -> Track:
    storage.exclude_range(track_id, start, end)
    track = storage.load_track(track_id)
    if track is None:
        raise ValueError(f"Track '{track_id}' does not exist.")
    return track


def restore_excluded_points(storage: Storage, track_id: str) -> int:
    return storage.restore_excluded_points(track_id)


def export_track(
    storage: Storage, track_id: str, destination: str | Path
) -> tuple[Path, int]:
    track = storage.load_track(track_id)
    if track is None:
        raise ValueError(f"Track '{track_id}' does not exist.")
    destination = Path(destination)
    segments = build_segments(track)
    point_count = sum(len(segment.points) for segment in segments)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=destination.parent,
            prefix=".polarsteps-",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary = Path(stream.name)
            write_gpx(track.name, segments, stream)
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return destination, point_count

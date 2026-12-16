"""Read, validate, and normalize Polarsteps locations JSON."""
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path

from .models import Point


def track_name_from_source(source: str | Path) -> str | None:
    """Derive a track name from a JSON filename."""
    filename = Path(source).name
    if Path(filename).suffix.lower() != ".json":
        return filename or None
    stem = Path(filename).stem
    if stem.lower() == "locations":
        return None
    return stem or None


def read_points(path: str | Path) -> list[Point]:
    """Validate every record and return points in chronological order."""
    with Path(path).open(encoding="utf-8-sig") as source:
        data = json.load(source)
    if not isinstance(data, dict) or not isinstance(data.get("locations"), list):
        raise ValueError("Expected an object containing a 'locations' array.")
    points = []
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    for index, record in enumerate(data["locations"]):
        try:
            if not isinstance(record, dict):
                raise ValueError("expected an object")
            values = {}
            for key in ("lat", "lon", "time"):
                value = record.get(key)
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError(f"'{key}' must be a number")
                if not math.isfinite(value):
                    raise ValueError(f"'{key}' must be finite")
                values[key] = value
            if not -90 <= values["lat"] <= 90:
                raise ValueError("latitude must be between -90 and 90")
            if not -180 <= values["lon"] <= 180:
                raise ValueError("longitude must be between -180 and 180")
            timestamp = epoch + timedelta(seconds=int(values["time"]))
            points.append(Point(float(values["lat"]), float(values["lon"]), timestamp))
        except (ValueError, OverflowError) as exc:
            raise ValueError(f"locations[{index}]: {exc}") from exc
    points.sort(key=lambda point: point.time)
    return points

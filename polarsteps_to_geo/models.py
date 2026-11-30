"""Qt- and database-independent domain types."""
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class Point:
    lat: float
    lon: float
    time: datetime
    excluded: bool = False


@dataclass(frozen=True, slots=True)
class Track:
    id: str
    name: str | None
    points: tuple[Point, ...]


@dataclass(frozen=True, slots=True)
class TrackSummary:
    id: str
    name: str | None
    point_count: int


@dataclass(frozen=True, slots=True)
class TrackSegment:
    """An ordered, contiguous group of points suitable for export."""

    points: tuple[Point, ...]

"""GPX 1.1 export."""
from html import escape
from typing import Protocol, Sequence

from ..models import TrackSegment


class TextWriter(Protocol):
    def write(self, text: str, /) -> int: ...


def write_gpx(
    track_name: str | None, segments: Sequence[TrackSegment], stream: TextWriter
) -> None:
    """Write a GPX track, preserving the order and boundaries of its segments."""
    stream.write('<?xml version="1.0" encoding="UTF-8"?>\n')
    stream.write(
        '<gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1" '
        'creator="polarsteps-to-geo">\n'
    )
    stream.write("  <trk>\n")
    if track_name:
        stream.write(f"    <name>{escape(track_name)}</name>\n")
    for segment in segments:
        stream.write("    <trkseg>\n")
        for point in segment.points:
            timestamp = point.time.isoformat().replace("+00:00", "Z")
            stream.write(
                f'      <trkpt lat="{point.lat}" lon="{point.lon}">'
                f"<time>{timestamp}</time></trkpt>\n"
            )
        stream.write("    </trkseg>\n")
    stream.write("  </trk>\n</gpx>\n")

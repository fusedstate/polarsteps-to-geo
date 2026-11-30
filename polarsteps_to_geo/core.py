"""Direct JSON-to-GPX conversion used by the command-line interface."""
import os
from pathlib import Path
import tempfile
from typing import Callable

from .exporters.gpx import TextWriter, write_gpx
from .models import Point, TrackSegment
from .polarsteps_json import read_points

# Preserve the original two-argument registry for existing integrations.
Exporter = Callable[[list[Point], TextWriter], None]
EXPORTERS: dict[str, Exporter] = {
    "gpx": lambda points, stream: write_gpx(
        None, [TrackSegment(tuple(points))], stream
    )
}


def convert(
    source: str | Path, destination: str | Path | None = None
) -> tuple[Path, int]:
    source = Path(source)
    destination = Path(destination) if destination is not None else source.with_suffix(".gpx")
    if source.resolve() == destination.resolve() or (
        source.exists() and destination.exists() and os.path.samefile(source, destination)
    ):
        raise ValueError("Input and output must be different files.")
    kind = destination.suffix.lower().lstrip(".")
    if kind not in EXPORTERS:
        raise ValueError(
            f"Unsupported output format '{kind}'. Supported: {', '.join(EXPORTERS)}"
        )
    points = read_points(source)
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
            EXPORTERS[kind](points, stream)
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return destination, len(points)

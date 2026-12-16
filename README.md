# polarsteps-to-geo
Convert Polarsteps Locations into geographical standard files

## Set up the environment

Install Conda or Miniforge, then create and activate the project environment:

```bash
conda env create -f environment.yml
conda activate py_polarsteps-to-geo
```

The environment uses Python 3.12 and installs the project in editable mode.

In Visual Studio Code add the newly created environment as Python interpreter in order to use the configuration from launch.json.

## Get locations.json from Polarsteps

The converter needs the `locations.json` file contained in your Polarsteps user data export.

1. Sign in to the Polarsteps website.
2. Open your account or profile settings and find the privacy or data-export section.
3. Request a copy of your user data. Polarsteps will prepare and provide the export, usually via a download link or notification.
4. Download the export archive and extract it.
5. Locate `locations.json` in the extracted files. Its exact location inside the export may vary.
6. Copy or move the file to the project directory, or pass its path to the converter.

For example:

```bash
polarsteps-to-geo -i /path/to/locations.json -o output.gpx
```

The file contains personal location data. Keep the export and generated GPX file private and do not commit them to the repository.

## Application structure

- `models.py` contains the Qt- and SQLite-independent point, track, and segment types.
- `polarsteps_json.py` validates and chronologically normalizes Polarsteps locations.
- `exporters/gpx.py` writes GPX 1.1 tracks, names, and ordered segments.
- `storage.py` owns SQLite schema versioning, track persistence, and point exclusion.
- `services.py` implements import, rename, exclusion, shared segment building, and export.
- `core.py` keeps the direct JSON-to-GPX `convert()` path used by the CLI.
- `gui/` contains the optional PySide6 Qt Widgets application. Edit
  `polarsteps_to_geo/gui/main.ui` with `pyside6-designer`. Its offline geographic
  view plots track coordinates; it can import, rename, delete, exclude a zero-based
  inclusive point range, and export a selected track as GPX. Deleting a track requires
  confirmation. Excluded points can be restored for the selected track. The plot
  draws unfilled lines, and the line color can be changed
  from the GUI. Data points can also be shown as dots with configurable color and
  size. The optional OpenStreetMap background is off by default; enabling it
  loads map tiles from the internet and shares the displayed tile coordinates with
  the tile server. Without the map, longitude and latitude use equal axis scaling.
  The GUI opens at the available screen height; use the mouse wheel
  to zoom, drag to pan, and "Zoom to fit" to restore the full track view. Track data
  is stored in the user's project directory at
  `database/tracks.sqlite3` (on Windows,
  `database\tracks.sqlite3`).

The CLI remains dependency-free. Install the GUI with `pip install ".[gui]"`, then
launch it with `polarsteps-to-geo-gui` (or `python -m polarsteps_to_geo.gui`).

## Build a Windows executable

With Python installed, run the following in PowerShell from the project directory:

```powershell
.\build_windows.ps1
```

The script installs the optional GUI and PyInstaller dependencies and creates
`dist\polarsteps-to-geo\polarsteps-to-geo.exe`. The Windows build must be run on
Windows.

The GUI's import dialog opens in the project `examples` folder in source builds
and in the bundled `examples` folder in the Windows executable.

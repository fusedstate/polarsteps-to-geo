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

$ErrorActionPreference = "Stop"

python -m pip install ".[gui,exe]"
python -m PyInstaller --noconfirm --clean --windowed --name polarsteps-to-geo `
    --collect-all PySide6 `
    --add-data "polarsteps_to_geo\gui\main.ui;polarsteps_to_geo\gui" `
    --add-data "examples;examples" `
    gui_app.py

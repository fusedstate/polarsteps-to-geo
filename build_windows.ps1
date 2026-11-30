$ErrorActionPreference = "Stop"

python -m pip install ".[gui,exe]"
python -m PyInstaller --noconfirm --clean --windowed --name polarsteps-to-geo `
    --collect-all PySide6 `
    --add-data "polarsteps_to_geo\gui\main.qml;polarsteps_to_geo\gui" `
    gui_app.py

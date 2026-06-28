#!/bin/sh
set -eu

python3 -m venv .build-venv
. .build-venv/bin/activate
python3 -m pip install '.[automation]' pyinstaller
# The project version may be unchanged between local builds. Reinstall the
# current working tree explicitly so PyInstaller never packages a stale copy.
python3 -m pip install --no-deps --force-reinstall .
python3 -m PyInstaller --noconfirm --clean --name WellceeBot --onedir scripts/entrypoint.py

echo "Built dist/WellceeBot/WellceeBot"

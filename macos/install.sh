#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
"$HOME/venvs/opticaltrain/bin/python" macos/build.py
dest="$HOME/Applications/Optical Train.app"
shortcut="$HOME/Desktop/Optical Train.app"
mkdir -p "$HOME/Applications"
if [ -e "$dest" ] || [ -L "$dest" ]; then
    echo "Application already exists at $dest" >&2
    exit 1
fi
ditto --norsrc --noextattr "build/Optical Train.app" "$dest"
codesign --force --sign - "$dest"
codesign --verify --strict "$dest"
"$dest/Contents/MacOS/OpticalTrain" --help
if [ ! -e "$shortcut" ] && [ ! -L "$shortcut" ]; then
    ln -s "$dest" "$shortcut"
fi
open "$dest"

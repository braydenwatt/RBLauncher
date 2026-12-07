#!/bin/bash
set -e

cd "$(dirname "$0")"
venv="$PWD/.venv"
if [[ ! -x "$venv/bin/python3" ]]; then
    python3 -m venv "$venv"
fi
if [[ ! -f "$venv/.rblauncher-requirements" ]] ||
   ! cmp -s requirements.txt "$venv/.rblauncher-requirements" ||
   ! "$venv/bin/python3" -c 'import PyQt5.QtCore, PyQt5.QtSvg, requests'; then
    "$venv/bin/python3" -m pip install -r requirements.txt
    cp requirements.txt "$venv/.rblauncher-requirements"
fi

export PATH="$venv/bin:$PATH"
bash python/scripts/create_minecraft_directory.sh
exec "$venv/bin/python3" python/new_launcher.pyw

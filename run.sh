#!/usr/bin/env bash
# Lanzador: funciona desde cualquier carpeta y sin activar el venv a mano.
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
export QT_QPA_PLATFORM=xcb
export LC_NUMERIC=C
exec "$DIR/venv/bin/python" "$DIR/main.py" "$@"

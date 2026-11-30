#!/bin/sh
# Linux desktop launcher. Keep the Windows .venv untouched on shared drives.
set -eu
cd -- "$(dirname -- "$0")"

if [ -z "${DISPLAY:-}" ]; then
    echo "Die Vorschau benötigt einen grafischen Desktop (X11 oder XWayland)." >&2
    echo "Ohne Anzeige ist die Kommandozeile über x3p_convert.py nutzbar." >&2
    exit 1
fi

probe() {
    "$1" -I -c 'import ctypes, sys, tkinter, venv, ensurepip; ctypes.CDLL("libXcursor.so.1"); sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1
}

py=.venv-linux/bin/python
if ! probe "$py"; then
    base=python3
    if ! probe "$base"; then
        base=/usr/bin/python3
    fi
    if ! probe "$base"; then
        if command -v apt-get >/dev/null 2>&1; then
            set -- apt-get install python3 python3-tk python3-venv libxcursor1
        elif command -v dnf >/dev/null 2>&1; then
            set -- dnf install python3 python3-tkinter python3-pip libXcursor
        else
            echo "Bitte Python 3.10+ mit Tkinter, venv/ensurepip und libXcursor installieren." >&2
            exit 1
        fi
        printf 'Voraussetzungen fehlen. Systempakete installieren (%s)? [j/N] ' "$*"
        IFS= read -r answer || exit 1
        case "$answer" in j|J|ja|Ja|JA|y|Y|yes) ;; *) exit 0 ;; esac
        if [ "$(id -u)" -ne 0 ]; then
            command -v sudo >/dev/null 2>&1 || { echo "Bitte als Administrator ausführen: $*" >&2; exit 1; }
            sudo "$@"
        else
            "$@"
        fi
        probe "$base" || { echo "Python 3.10+ mit Tk und venv ist weiterhin nicht verfügbar." >&2; exit 1; }
    fi
    "$base" -m venv .venv-linux
fi
if ! "$py" -I -c 'import ezdxf, tkinterdnd2; from PIL.Image import Resampling; from PIL import ImageTk' >/dev/null 2>&1; then
    "$py" -m pip install ezdxf tkinterdnd2 'Pillow>=9.1'
fi
exec "$py" x3p_gui.py

# -*- mode: python -*-
# Construir:  pyinstaller voltone.spec
# Antes, la carpeta libs/ debe tener (lo hace el flujo de GitHub Actions):
#   libmpv-2.dll (solo Windows), yt-dlp(.exe) y deno(.exe)
import os, sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules, collect_data_files

hidden = collect_submodules("yt_dlp") + [
    "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtQuickWidgets", "PySide6.QtOpenGL", "PySide6.QtSvg",
]
if sys.platform == "win32":
    hidden += ["soundcard"]
datas = [("qml", "qml")] + collect_data_files("yt_dlp")
try:
    hidden += collect_submodules("winrt")
except Exception:
    pass
try:
    hidden += collect_submodules("yt_dlp_ejs")
    datas += collect_data_files("yt_dlp_ejs")
except Exception:
    pass
binaries = []
for f in Path("libs").glob("*"):
    if f.is_file():
        # la DLL de mpv junto al programa; yt-dlp y deno en bin/ (el programa los pone en el PATH)
        binaries.append((str(f), "." if f.name.lower().startswith(("libmpv", "mpv", "vulkan")) else "bin"))

icon = "assets/icon.ico" if os.path.exists("assets/icon.ico") else None
a = Analysis(["main.py"], pathex=["."], binaries=binaries, datas=datas, hiddenimports=hidden, noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="VOLTONE", console=False, icon=icon)
coll = COLLECT(exe, a.binaries, a.datas, name="VOLTONE")

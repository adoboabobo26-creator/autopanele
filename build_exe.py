"""
Surenka AutoPanele.exe (vienas failas, be terminalo lango) pagrindiniame aplanke (vienu aukščiau nei „kodas“).

    py -m pip install pyinstaller pystray pillow playwright PySide6-Essentials
    py kodas\build_exe.py

Duomenys (nustatymai, statistika, žurnalas, naršyklės profilis) – aplanke „duomenys“ šalia AutoPanele.exe.
Pakeitus .py failus – paleisk šį failą dar kartą.
"""

import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent          # aplankas „kodas“
OUT = HERE.parent if HERE.name.lower() == "kodas" else HERE   # AutoPanele.exe – pagrindiniame aplanke
WORK = Path(tempfile.gettempdir()) / "autopanele-build"


def main():
    try:
        import PyInstaller.__main__
        import PySide6
        import pystray  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError as e:
        sys.exit(f"Trūksta paketo ({e.name}). Įdiek: py -m pip install pyinstaller pystray pillow")

    sys.path.insert(0, str(HERE))
    import autopanele_gui

    WORK.mkdir(parents=True, exist_ok=True)
    icon = WORK / "autopanele.ico"
    autopanele_gui.save_icon(icon)

    exe = OUT / "AutoPanele.exe"
    if exe.exists():
        try:
            exe.rename(exe)  # jei programa veikia, failas užrakintas
        except OSError:
            sys.exit("AutoPanele.exe dabar veikia – pirma ją uždaryk (piktograma prie laikrodžio → Išeiti).")

    PyInstaller.__main__.run([
        str(HERE / "autopanele_qt.py"),
        "--name", "AutoPanele",
        "--onefile",
        "--add-data", f"{HERE / 'logo.png'};.",
        "--windowed",                       # be terminalo lango
        "--icon", str(icon),
        "--distpath", str(OUT),
        "--workpath", str(WORK / "work"),
        "--specpath", str(WORK),
        "--paths", str(HERE),
        "--hidden-import", "autopanele",
        "--exclude-module", "tkinter",
        "--hidden-import", "autopanele_moduliai",
        "--exclude-module", "autopanele_puslapiai",
        "--exclude-module", "autopanele_ui",
        "--hidden-import", "autopanele_keliai",
        "--hidden-import", "autopanele_atnaujinimas",
        "--hidden-import", "pystray._win32",
        "--noconfirm",
        "--clean",
        "--log-level", "WARN",
    ])
    shutil.rmtree(WORK / "work", ignore_errors=True)
    print(f"\nParuošta: {exe}")


if __name__ == "__main__":
    main()

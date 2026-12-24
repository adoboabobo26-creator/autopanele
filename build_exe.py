"""
Surenka AutoPanele.exe (vienas failas, be terminalo lango) pagrindiniame aplanke (vienu aukščiau nei „kodas“).

    py -m pip install pyinstaller pystray pillow playwright PySide6-Essentials
    py kodas\build_exe.py

Duomenys (nustatymai, statistika, žurnalas, naršyklės profilis) – aplanke „duomenys“ šalia AutoPanele.exe.
Pakeitus .py failus – paleisk šį failą dar kartą.
"""

import importlib.util
import logging
import re
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent          # aplankas „kodas“
OUT = HERE.parent if HERE.name.lower() == "kodas" else HERE   # AutoPanele.exe – pagrindiniame aplanke
WORK = Path(tempfile.gettempdir()) / "autopanele-build"


class MissingModules(logging.Handler):
    """
    Trūkstant atminties PyInstaller kartais neranda esančių modulių, tik perspėja ir surenka programą, kuri nepasileidžia
    (2026-12-22: „No module named ctypes._layout“). Čia įsimenami moduliai, kurie iš tiesų yra, bet į .exe nepateko.
    """
    def __init__(self):
        super().__init__(logging.WARNING)
        self.names = []

    def emit(self, record):
        m = re.search(r'[Hh]idden import "([\w.]+)" not found', record.getMessage())
        if m and self.exists(m[1]):
            self.names.append(m[1])

    @staticmethod
    def exists(name):
        importlib.invalidate_caches()
        try:
            return importlib.util.find_spec(name) is not None
        except (ImportError, ValueError):
            return False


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

    missing = MissingModules()
    logging.getLogger("PyInstaller").addHandler(missing)
    PyInstaller.__main__.run([
        str(HERE / "paleisti.py"),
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
        "--hidden-import", "autopanele_keliai",
        "--hidden-import", "autopanele_atnaujinimas",
        "--hidden-import", "pystray._win32",
        "--noconfirm",
        "--clean",
        "--log-level", "WARN",
    ])
    shutil.rmtree(WORK / "work", ignore_errors=True)
    if missing.names:
        sys.exit(f"\nNEPAVYKO: į .exe nepateko {', '.join(missing.names)} – tikriausiai trūko atminties. "
                 "Uždaryk kitas programas ir paleisk dar kartą. Šio AutoPanele.exe nenaudok.")
    print("Tikrinama, ar surinkta programa pasileidžia...")
    from autopanele_atnaujinimas import self_test
    try:
        self_test(exe)
    except RuntimeError:
        sys.exit("\nNEPAVYKO: surinktas AutoPanele.exe nepasileidžia. Šio AutoPanele.exe nenaudok.")
    print(f"\nParuošta: {exe}")


if __name__ == "__main__":
    main()

"""
Kur kas guli:
    AutoPanele.exe   – pagrindiniame aplanke (vienintelis failas, kurį reikia matyti)
    duomenys\\        – nustatymai, statistika, žurnalas, naršyklės profilis, prisijungimas (asmeniška – nesiųsti!)
    kodas\\           – .py failai (reikia tik norint surinkti naują .exe)

Senesnės versijos duomenis laikė šalia .exe – paleidus jie perkeliami į „duomenys“ automatiškai.
"""

import os
import sys
import tempfile
from pathlib import Path

CHECK_FLAG = "--patikra"   # programa tik pasitikrina, ar pasileidžia (žr. paleisti.py)

FROZEN = getattr(sys, "frozen", False)
ROOT = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent
if not FROZEN and ROOT.name.lower() == "kodas":   # paleista iš kodo aplanko – duomenys tie patys, kaip .exe
    ROOT = ROOT.parent
DATA_DIR = ROOT / "duomenys"
# Patikroms – kitas aplankas, kad žaidėjos duomenys nebūtų nei skaitomi, nei keičiami
OTHER_DATA = (tempfile.mkdtemp(prefix="autopanele-patikra-") if CHECK_FLAG in sys.argv
              else os.environ.get("AUTOPANELE_DUOMENYS"))
if OTHER_DATA:
    DATA_DIR = Path(OTHER_DATA)

# Failai ir aplankai, kuriuos senesnės versijos laikė šalia .exe / .py
DATA_NAMES = [
    "autopanele-busena.json", "autopanele-statistika.json", "autopanele-dienos.csv",
    "autopanele-prisijungimas.json", "autopanele-langas.json", ".env",
    "autopanele.log", "autopanele.log.1", "autopanele.log.2",
    "browser-profile", "klaidos",
]


def prepare():
    """Sukuria „duomenys“ ir perkelia į jį senus duomenų failus (tik tuos, kurių ten dar nėra)."""
    try:
        DATA_DIR.mkdir(exist_ok=True)
    except OSError:
        return
    if OTHER_DATA:
        return
    for name in DATA_NAMES:
        old, new = ROOT / name, DATA_DIR / name
        if old.exists() and not new.exists():
            try:
                os.rename(old, new)   # tik perkėlimas (ne kopijavimas): jei failas užimtas – paliekamas, kitą kartą
            except OSError:
                pass


prepare()

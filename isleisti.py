"""
Išleisti naują versiją draugams (jų programos pasiūlys atnaujinti per kelias valandas).

    1. Faile autopanele.py padidink VERSION (pvz. "5.0" -> "5.1").
    2. Į naujienos.txt surašyk, kas naujo (rodoma draugams atnaujinimo juostoje).
    3. Uždaryk AutoPanelę (Išeiti) ir paleisk:  py kodas\\isleisti.py

Surenkamas AutoPanele.exe, atidaromas GitHub naujo išleidimo puslapis su užpildyta versija ir naujienomis,
o failų naršyklėje pažymimas AutoPanele.exe – nutempk jį į puslapį ir spausk „Publish release“.
(Jei įdiegtas GitHub CLI „gh“ ir esi prisijungęs – išleidžiama iš karto, be naršyklės.)
"""

import re
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent if HERE.name.lower() == "kodas" else HERE
EXE = ROOT / "AutoPanele.exe"


def read(pattern, file):
    m = re.search(pattern, (HERE / file).read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else ""


def main():
    version = read(r'^VERSION = "([^"]+)"', "autopanele.py")
    repo = read(r'^UPDATE_REPO = "([^"]*)"', "autopanele_atnaujinimas.py")
    if not repo:
        sys.exit("Neįrašyta GitHub saugykla: faile autopanele_atnaujinimas.py nustatyk UPDATE_REPO = \"vardas/saugykla\".")
    notes_file = HERE / "naujienos.txt"
    notes = notes_file.read_text(encoding="utf-8").strip() if notes_file.exists() else ""
    tag = f"v{version}"
    title = f"AutoPanelė {tag}"
    print(f"Išleidžiama {title} į github.com/{repo}")

    if subprocess.call([sys.executable, str(HERE / "build_exe.py")]) != 0:
        sys.exit("Nepavyko surinkti .exe – žr. klaidą aukščiau.")

    gh = shutil.which("gh")
    if gh:
        cmd = [gh, "release", "create", tag, f"{EXE}#AutoPanele.exe", "--repo", repo, "--title", title,
               "--notes", notes or title]
        if subprocess.call(cmd) == 0:
            print(f"Išleista: https://github.com/{repo}/releases/tag/{tag}")
            return
        print("gh nepavyko – atidaromas puslapis naršyklėje.")

    url = (f"https://github.com/{repo}/releases/new?tag={quote(tag)}&title={quote(title)}"
           f"&body={quote(notes)}")
    webbrowser.open(url)
    subprocess.Popen(["explorer", "/select,", str(EXE)])
    print("Atidarytas GitHub puslapis: nutempk pažymėtą AutoPanele.exe į „Attach binaries“ ir spausk „Publish release“.")
    print("Failo pavadinimas turi likti AutoPanele.exe.")


if __name__ == "__main__":
    main()

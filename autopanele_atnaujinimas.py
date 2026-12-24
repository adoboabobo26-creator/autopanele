"""
Atnaujinimai per GitHub Releases.

Kaip išleisti naują versiją: kodas\\isleisti.py (padidink VERSION faile autopanele.py, paleisk – surinks .exe ir
atvers GitHub išleidimo puslapį). Programa kas 6 val. pasitikrina naujausią išleidimą ir pasiūlo atnaujinti.

Atnaujinant: naujas AutoPanele.exe atsisiunčiamas į duomenys\\atnaujinimas, patikrinamas (dydis, SHA-256,
.exe antraštė, ar programa pasileidžia: --patikra), veikiantis .exe pervadinamas į duomenys\\AutoPanele.senas.exe, naujasis padedamas į jo vietą
ir paleidžiamas su --po-atnaujinimo (jis palaukia, kol senoji programa užsidarys, ir senąjį failą ištrina).
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from autopanele_keliai import CHECK_FLAG, DATA_DIR, FROZEN

# GitHub saugykla, kurioje skelbiami išleidimai: "vartotojas/pavadinimas". Tuščia – atnaujinimai išjungti.
UPDATE_REPO = "adoboabobo26-creator/autopanele"

ASSET_NAME = "AutoPanele.exe"
CHECK_EVERY_H = 6
AFTER_UPDATE_FLAG = "--po-atnaujinimo"
OLD_EXE = DATA_DIR / "AutoPanele.senas.exe"
DOWNLOAD_DIR = DATA_DIR / "atnaujinimas"
USER_AGENT = "AutoPanele-atnaujinimai"


def api_url():
    # Tik bandymams: vietinis netikras serveris (http://127.0.0.1:...). Kiti adresai nepriimami.
    test = os.environ.get("AUTOPANELE_UPDATE_API", "")
    if test and urlparse(test).hostname in ("127.0.0.1", "localhost"):
        return test
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", UPDATE_REPO or ""):
        return ""
    return f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest"


def enabled():
    return bool(api_url()) and (FROZEN or bool(os.environ.get("AUTOPANELE_UPDATE_API")))


def parse_version(text):
    nums = re.findall(r"\d+", str(text or ""))
    return tuple(int(n) for n in nums[:4]) if nums else ()


def newer(remote, local):
    return parse_version(remote) > parse_version(local)


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(req, timeout=timeout)


def _allowed_download(url):
    host = urlparse(url).hostname or ""
    if os.environ.get("AUTOPANELE_UPDATE_API") and host in ("127.0.0.1", "localhost"):
        return True
    return urlparse(url).scheme == "https" and (host == "github.com" or host.endswith(".githubusercontent.com"))


def published():
    """Paskutinio išleidimo žyma, pvz. „v5.5“; tuščia, jei dar nieko neišleista."""
    try:
        with _get(api_url()) as r:
            return json.load(r).get("tag_name") or ""
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return ""
        raise


def check(current_version):
    """Grąžina naujesnio išleidimo aprašą arba None. Klaidos (nėra interneto ir pan.) – None."""
    url = api_url()
    if not url:
        return None
    try:
        with _get(url) as r:
            rel = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:   # išleidimų dar nėra
            return None
        raise
    if rel.get("draft") or rel.get("prerelease"):
        return None
    tag = rel.get("tag_name") or rel.get("name") or ""
    if not newer(tag, current_version):
        return None
    asset = next((a for a in rel.get("assets") or [] if a.get("name", "").lower() == ASSET_NAME.lower()), None)
    if not asset or not _allowed_download(asset.get("browser_download_url", "")):
        return None
    digest = asset.get("digest") or ""
    return {
        "version": ".".join(str(n) for n in parse_version(tag)),
        "notes": (rel.get("body") or "").strip(),
        "url": asset["browser_download_url"],
        "size": int(asset.get("size") or 0),
        "sha256": digest.split(":", 1)[1].lower() if digest.lower().startswith("sha256:") else "",
        "page": rel.get("html_url") or "",
    }


def download(info, progress=None):
    """Atsisiunčia ir patikrina naują .exe. Grąžina jo kelią. Nepavykus – išimtis su suprantamu tekstu."""
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    dest = DOWNLOAD_DIR / ASSET_NAME
    part = dest.with_suffix(".dalis")
    h = hashlib.sha256()
    got = 0
    with _get(info["url"], timeout=60) as r, open(part, "wb") as f:
        total = info.get("size") or int(r.headers.get("Content-Length") or 0)
        while True:
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            f.write(chunk)
            h.update(chunk)
            got += len(chunk)
            if progress and total:
                progress(min(got / total, 1.0))
    try:
        if info.get("size") and got != info["size"]:
            raise RuntimeError(f"atsisiųsta {got} B, o turėjo būti {info['size']} B")
        if info.get("sha256") and h.hexdigest() != info["sha256"]:
            raise RuntimeError("failo kontrolinė suma nesutampa (SHA-256)")
        with open(part, "rb") as f:
            if f.read(2) != b"MZ":
                raise RuntimeError("atsisiųstas failas nėra programa (.exe)")
        if got < 5_000_000:
            raise RuntimeError("atsisiųstas failas per mažas")
        os.replace(part, dest)
    except Exception:
        try:
            part.unlink()
        except OSError:
            pass
        raise
    return dest


def _own_env():
    """Aplinka kitam AutoPanele.exe: savarankiška programa, o ne šios „vaikas“."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("_PYI", "_MEI"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def self_test(exe, timeout=180):
    """
    Ar programa šiame kompiuteryje tikrai pasileidžia: ji paleidžiama su --patikra (be lango ir roboto, žr. paleisti.py).
    Jei ne – RuntimeError, ir veikianti programa lieka nepakeista.
    """
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen([str(exe), CHECK_FLAG], cwd=str(Path(exe).parent), env=_own_env(), creationflags=flags,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        code = proc.wait(timeout)
    except subprocess.TimeoutExpired:
        if os.name == "nt":   # .exe paleidžia dar vieną procesą – sustabdomi abu
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, creationflags=flags)
        proc.kill()
        raise RuntimeError("nauja versija per ilgai nepasileidžia, todėl palikta dabartinė") from None
    if code:
        raise RuntimeError("nauja versija šiame kompiuteryje nepasileidžia, todėl palikta dabartinė")


def install_and_restart(new_exe, extra_args=()):
    """Pakeičia veikiantį .exe nauju ir paleidžia jį. Po to šią programą reikia uždaryti."""
    exe = Path(sys.executable).resolve()
    try:
        OLD_EXE.unlink()
    except FileNotFoundError:
        pass
    os.replace(exe, OLD_EXE)          # veikiančio .exe ištrinti negalima, bet pervadinti – galima
    try:
        os.replace(new_exe, exe)
    except OSError:
        os.replace(OLD_EXE, exe)      # nepavyko – grąžinamas senasis
        raise
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0   # DETACHED_PROCESS | NEW_PROCESS_GROUP
    subprocess.Popen([str(exe), AFTER_UPDATE_FLAG, *extra_args], cwd=str(exe.parent), env=_own_env(),
                     creationflags=flags, close_fds=True)


def cleanup_after_update():
    """Paleidus naują versiją: ištrinamas senasis .exe (kai jau nebeveikia) ir atsisiuntimų aplankas."""
    for _ in range(30):
        try:
            OLD_EXE.unlink()
            break
        except FileNotFoundError:
            break
        except OSError:
            time.sleep(1)
    try:
        for p in DOWNLOAD_DIR.glob("*"):
            p.unlink()
        DOWNLOAD_DIR.rmdir()
    except OSError:
        pass

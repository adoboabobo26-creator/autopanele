"""
Paleidžia visas patikras (test_*.py) po kelias vienu metu, be žaidimo ir neliesdamas tikrų duomenų.

    py kodas\\patikros.py
"""
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
AT_ONCE = 3
LIMIT_SEC = 300


def jobs():
    """Ilgiausias failas padalijamas pagal klases, kad visos patikros trumpiau truktų."""
    out = []
    for path in sorted(HERE.glob("test_*.py")):
        classes = re.findall(r"^class (\w+)\(unittest\.TestCase\)", path.read_text(encoding="utf-8"), re.M)
        out += [(path.name, name) for name in classes] if path.name == "test_uzstrigimas.py" else [(path.name, "")]
    return sorted(out, key=lambda j: j[0] not in ("test_uzstrigimas.py", "test_qt.py"))   # ilgosios – pirmos


def run_one(job):
    name, part = job
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="autopanele-test-", ignore_cleanup_errors=True) as data:
        env = {**os.environ, "AUTOPANELE_DUOMENYS": data, "PYTHONIOENCODING": "utf-8"}
        try:
            r = subprocess.run([sys.executable, str(HERE / name), *([part] if part else [])], cwd=HERE, env=env,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=LIMIT_SEC)
            ok, text = r.returncode == 0, r.stderr or r.stdout
        except subprocess.TimeoutExpired:
            ok, text = False, f"nebaigė per {LIMIT_SEC} s"
    title = f"{name} {part}".strip()
    print(f"{'gerai ' if ok else 'BLOGAI'} {time.monotonic() - start:4.0f} s  {title}", flush=True)
    if not ok:
        print(text[-3000:], flush=True)
    return None if ok else title


def run():
    """Paleidžia visas patikras. Grąžina nepavykusių sąrašą."""
    with ThreadPoolExecutor(AT_ONCE) as pool:
        return [failed for failed in pool.map(run_one, jobs()) if failed]


if __name__ == "__main__":
    bad = run()
    sys.exit("\nNepavyko: " + ", ".join(bad) if bad else print("\nVisos patikros pavyko."))

# AutoPanelė

SuperPanelės robotas – žaidžia už tave, kol esi užsiėmusi.

## Atsisiųsti

**[⬇ AutoPanele.exe](https://github.com/adoboabobo26-creator/autopanele/releases/latest/download/AutoPanele.exe)** – naujausia versija, nieko diegti nereikia.

1. Įdėk `AutoPanele.exe` į atskirą aplanką (pvz. Dokumentai\AutoPanele) ir paleisk.
2. Jei Windows parodys mėlyną langą „Windows protected your PC“ – spausk **More info** → **Run anyway**.
3. Pirmą kartą programa pati atsisiųs naršyklę (kelios minutės) ir paprašys prisijungti prie žaidimo.

Atnaujinimai ateina patys – programoje atsiras mygtukas **Atnaujinti**.

## Naršyklė nuo v5.9

- **Pradžia.** Robotui atliekant užduotį, apačioje dešinėje rodoma žaidimo peržiūra. Spustelėk vaizdą, kad jį padidintum. Mygtukas **Veikla** grąžina pranešimus.
- **Naršyklė.** Gali stebėti žaidimą, slėpti vaizdą ir keisti peržiūros parinktis. **Visas ekranas** padidina vaizdą. Grįžk paspaudusi **Esc**.
- **Perimti kontrolę.** Robotas sustoja ir atveria tau skirtą žaidimo kortelę. Paspausk **Grąžinti robotui**, kai baigsi. Po 20 min. neveiklumo valdymas grįžta automatiškai. Laiką gali pakeisti.
- **Atskirame lange.** Jeigu žaisti programoje nepatogu, atverk atskirą „Chromium“ langą. Keičiant režimą žaidimas atveriamas iš naujo, todėl pirmiausia užbaik pradėtą veiksmą. Jei perėmus kontrolę nepavyksta gauti vaizdo, programa bando atverti atskirą langą pati.

## Kodas

`.py` failai – programos kodas (`autopanele.py` – robotas, `renginiai/` – po failą kiekvienam renginiui, `autopanele_qt*.py` – langas, `test_*.py` – patikros).

- Paleisti iš kodo: `py paleisti.py`
- Visos patikros: `py patikros.py`
- Išleisti naują versiją: `py isleisti.py`
- Surinkti tik `.exe`: `py build_exe.py` (reikia Python ir `pip install pyinstaller pystray pillow playwright PySide6-Essentials`).

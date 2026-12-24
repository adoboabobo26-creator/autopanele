"""
Nuo čia pasileidžia AutoPanele.exe.

Su --patikra langas neatidaromas ir robotas nepaleidžiamas: programa tik pasitikrina, ar šiame kompiuteryje viskas
įsikelia, ir baigiasi su kodu 0 (gerai) arba 1. Taip patikrinamas ką tik surinktas .exe ir atsisiųstas atnaujinimas.
"""
import sys

from autopanele_keliai import CHECK_FLAG


def check():
    import os
    import shutil
    import traceback

    from autopanele_keliai import OTHER_DATA
    code = 1
    try:
        from autopanele_qt import self_check
        self_check()
        code = 0
    except BaseException:   # .exe be terminalo klaidą parodytų lange ir lauktų – o čia jos laukia kita programa
        if sys.stderr:
            traceback.print_exc()
            sys.stderr.flush()
    finally:
        if OTHER_DATA:
            shutil.rmtree(OTHER_DATA, ignore_errors=True)   # tik patikros laikinas aplankas, niekada ne „duomenys“
        os._exit(code)


if __name__ == "__main__":
    if CHECK_FLAG in sys.argv:
        check()
    from autopanele_qt import start
    start()

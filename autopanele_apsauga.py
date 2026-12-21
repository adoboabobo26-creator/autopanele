"""
Slaptažodžio apsauga: Windows (DPAPI) užšifruoja jį šio kompiuterio šio vartotojo raktu.
Nukopijavus aplanką „duomenys“ kitur, slaptažodžio perskaityti nebeįmanoma – tada jį reikia įvesti iš naujo.
"""

import base64
import ctypes
import os

AVAILABLE = os.name == "nt"
_UI_FORBIDDEN = 0x1   # niekada nerodyti Windows langų


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.POINTER(ctypes.c_char))]


def _call(name, raw):
    if not AVAILABLE:
        raise OSError("DPAPI yra tik Windows")
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    fn = getattr(crypt32, name)
    fn.argtypes = [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                   ctypes.c_uint32, ctypes.POINTER(_Blob)]
    fn.restype = ctypes.c_int
    buf = ctypes.create_string_buffer(raw, len(raw))
    src = _Blob(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    dst = _Blob()
    if not fn(ctypes.byref(src), None, None, None, None, _UI_FORBIDDEN, ctypes.byref(dst)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(dst.data, dst.size)
    finally:
        kernel32.LocalFree(ctypes.cast(dst.data, ctypes.c_void_p))


def protect(text):
    return base64.b64encode(_call("CryptProtectData", text.encode("utf-8"))).decode("ascii")


def unprotect(token):
    """Iššifruoja. Kitame kompiuteryje ar kitam vartotojui, taip pat sugadinus – OSError arba ValueError."""
    return _call("CryptUnprotectData", base64.b64decode(token, validate=True)).decode("utf-8")

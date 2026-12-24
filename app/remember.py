"""Local, opt-in site cookies. Never fall back to an unprotected file."""
import ctypes as ct
import sys

from PySide6.QtCore import QIODevice, QSaveFile

from app.sites import SITES, filter_cookies


class _Blob(ct.Structure):
    _fields_ = [("size", ct.c_uint32), ("data", ct.c_void_p)]


def _protect(site, data, *, decrypt=False):
    if sys.platform != "win32":
        raise OSError("Windows DPAPI unavailable")
    api = ct.WinDLL("crypt32", use_last_error=True)
    crypt = api.CryptUnprotectData if decrypt else api.CryptProtectData
    ptr = ct.POINTER(_Blob)
    crypt.argtypes = [ptr, ct.c_void_p, ptr, ct.c_void_p, ct.c_void_p, ct.c_uint32, ptr]
    crypt.restype = ct.c_int
    free = ct.WinDLL("kernel32").LocalFree
    free.argtypes = [ct.c_void_p]
    free.restype = ct.c_void_p
    context = ("VideoDesk/login/v1/" + SITES[site][0]).encode()
    source = _Blob(len(data), ct.cast(ct.c_char_p(data), ct.c_void_p))
    entropy = _Blob(len(context), ct.cast(ct.c_char_p(context), ct.c_void_p))
    result = _Blob()
    # CRYPTPROTECT_UI_FORBIDDEN, current user only.
    if not crypt(source, None, entropy, None, None, 1, result):
        raise ct.WinError(ct.get_last_error())
    try:
        return ct.string_at(result.data, result.size)
    finally:
        if decrypt:
            ct.memset(result.data, 0, result.size)
        free(result.data)


def path(root, site):
    return root / "logins" / (SITES[site][0] + ".dpapi")


def save(root, site, data):
    encrypted = _protect(site, filter_cookies(data, site))
    dest = path(root, site)
    dest.parent.mkdir(parents=True, exist_ok=True)
    output = QSaveFile(str(dest))
    if not output.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError("Cannot create login file")
    if output.write(encrypted) != len(encrypted) or not output.commit():
        raise OSError("Cannot save login file")


def load(root, site):
    with path(root, site).open("rb") as source:
        data = source.read(3 * 1024 * 1024)
    if not data or len(data) >= 3 * 1024 * 1024:
        raise ValueError("Invalid login file")
    return filter_cookies(_protect(site, data, decrypt=True), site)

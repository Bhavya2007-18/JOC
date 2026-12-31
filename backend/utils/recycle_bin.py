"""Move files to the Windows Recycle Bin so cleanup mistakes can be undone."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

_FO_DELETE = 0x0003
_FOF_SILENT = 0x0004
_FOF_NOCONFIRMATION = 0x0010
_FOF_ALLOWUNDO = 0x0040
_FOF_NOERRORUI = 0x0400
# Ask the user if Windows would otherwise delete permanently (no bin on that drive).
_FOF_WANTNUKEWARNING = 0x4000


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", wintypes.UINT),
        ("pFrom", ctypes.c_void_p),
        ("pTo", ctypes.c_void_p),
        ("fFlags", ctypes.c_ushort),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


def send_to_recycle_bin(path: str) -> bool:
    """Recycle one file. Returns True only if the file is gone afterwards."""
    if os.name != "nt":
        return False

    full_path = os.path.abspath(path)
    if not os.path.isfile(full_path):
        return False

    # pFrom is a list of strings and must end with two NUL characters.
    source = ctypes.create_unicode_buffer(full_path + "\0")
    operation = _SHFILEOPSTRUCTW(
        wFunc=_FO_DELETE,
        pFrom=ctypes.cast(source, ctypes.c_void_p),
        fFlags=_FOF_ALLOWUNDO | _FOF_NOCONFIRMATION | _FOF_SILENT | _FOF_NOERRORUI | _FOF_WANTNUKEWARNING,
    )
    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))
    return result == 0 and not operation.fAnyOperationsAborted and not os.path.exists(full_path)

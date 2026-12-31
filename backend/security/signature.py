"""Authenticode signature lookup, cached per file version."""

from __future__ import annotations

import json
import logging
import os
import subprocess
import threading
from typing import Dict, Iterable, Optional, Tuple

logger = logging.getLogger(__name__)

VALID = "valid"
UNSIGNED = "unsigned"
INVALID = "invalid"  # tampered, revoked or untrusted
UNKNOWN = "unknown"  # could not be checked

_CHECK_TIMEOUT_SECONDS = 45
_CREATE_NO_WINDOW = 0x08000000

# Paths arrive as JSON on stdin, so file names are never interpreted as code.
_SCRIPT = (
    "[Console]::InputEncoding=[Text.Encoding]::UTF8;"
    "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
    "$paths=[Console]::In.ReadToEnd()|ConvertFrom-Json;"
    "$out=foreach($p in $paths){"
    "$s=Get-AuthenticodeSignature -LiteralPath $p -ErrorAction SilentlyContinue;"
    "[pscustomobject]@{path=$p;status=[string]$s.Status}};"
    "ConvertTo-Json -Compress -InputObject @($out)"
)

_cache: Dict[Tuple[str, int, int], str] = {}
_lock = threading.Lock()


def _file_key(path: str) -> Optional[Tuple[str, int, int]]:
    try:
        stat = os.stat(path)
    except OSError:
        return None
    return (os.path.normcase(path), stat.st_mtime_ns, stat.st_size)


def _to_verdict(status: str) -> str:
    if status == "Valid":
        return VALID
    if status == "NotSigned":
        return UNSIGNED
    if status in {"HashMismatch", "NotTrusted"}:
        return INVALID
    return UNKNOWN


def _query(paths: list[str]) -> Dict[str, str]:
    powershell = os.path.join(
        os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe"
    )
    # A PowerShell 7 parent leaves module paths behind that break this cmdlet in 5.1.
    env = {key: value for key, value in os.environ.items() if key.upper() != "PSMODULEPATH"}
    completed = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", _SCRIPT],
        input=json.dumps(paths).encode("utf-8"),
        capture_output=True,
        timeout=_CHECK_TIMEOUT_SECONDS,
        creationflags=_CREATE_NO_WINDOW,
        env=env,
        check=True,
    )
    rows = json.loads(completed.stdout.decode("utf-8") or "[]")
    return {row["path"]: _to_verdict(row["status"]) for row in rows}


def get_signatures(paths: Iterable[str]) -> Dict[str, str]:
    """Return a verdict per path. Only files not seen before are actually checked."""
    keys = {path: _file_key(path) for path in dict.fromkeys(paths) if path}
    if os.name != "nt":
        return {path: UNKNOWN for path in keys}

    with _lock:
        pending = [path for path, key in keys.items() if key and key not in _cache]
        if pending:
            try:
                for path, verdict in _query(pending).items():
                    key = keys.get(path)
                    if key:
                        _cache[key] = verdict
            except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
                logger.warning("Signature check failed: %s", exc)
        return {path: _cache.get(key, UNKNOWN) if key else UNKNOWN for path, key in keys.items()}

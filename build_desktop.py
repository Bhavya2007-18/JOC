"""One-command Windows Desktop (.exe) builder for JOC — The Sentinel Engine.

Usage:
    python build_desktop.py                # Single-file dist/JOC_Sentinel.exe
    python build_desktop.py --onedir       # Fast-startup folder dist/JOC_Sentinel/
    python build_desktop.py --admin        # Embed Windows UAC Administrator manifest
    python build_desktop.py --skip-ui      # Reuse existing backend/frontend_dist
"""

from __future__ import annotations

import argparse
import datetime
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import traceback
import zlib

ROOT_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = ROOT_DIR / "frontend_new"
FRONTEND_BUILD_OUT = FRONTEND_DIR / "dist"
BACKEND_DIR = ROOT_DIR / "backend"
BACKEND_FRONTEND_DIST = BACKEND_DIR / "frontend_dist"
ICON_PATH = BACKEND_DIR / "assets" / "joc.ico"
SPEC_PATH = ROOT_DIR / "JOC_Sentinel.spec"
BUILD_LOG_PATH = ROOT_DIR / "build_desktop.log"


def _log(msg: str) -> None:
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{stamp}] {msg}"
    print(msg, flush=True)
    try:
        with open(BUILD_LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


def _build_repaired_env() -> dict[str, str]:
    """Repair broken Windows PATH so cmd.exe, PowerShell, Node.js, npm, and PyInstaller resolve."""
    env = os.environ.copy()
    sys_root = env.get("SystemRoot") or r"C:\Windows"
    local_app = env.get("LOCALAPPDATA") or ""
    roaming_app = env.get("APPDATA") or ""
    prog_files = env.get("ProgramFiles") or r"C:\Program Files"
    prog_x86 = env.get("ProgramFiles(x86)") or r"C:\Program Files (x86)"
    nvm_symlink = env.get("NVM_SYMLINK") or r"C:\Program Files\nodejs"

    extra_dirs = [
        str(Path(sys.executable).resolve().parent),
        str(Path(sys.executable).resolve().parent / "Scripts"),
        os.path.join(prog_files, "nodejs"),
        os.path.join(prog_x86, "nodejs"),
        os.path.join(local_app, "Programs", "nodejs") if local_app else "",
        os.path.join(local_app, "fnm_multishells") if local_app else "",
        os.path.join(roaming_app, "npm") if roaming_app else "",
        nvm_symlink,
        os.path.join(sys_root, "System32"),
        sys_root,
        os.path.join(sys_root, "System32", "Wbem"),
        os.path.join(sys_root, "System32", "WindowsPowerShell", "v1.0"),
    ]

    # Also check nvm4w / Volta / Scoop / Chocolatey common Node locations
    home = Path.home()
    for candidate in (
        home / "AppData" / "Local" / "Volta" / "bin",
        home / "scoop" / "apps" / "nodejs" / "current",
        home / "scoop" / "shims",
        Path(r"C:\ProgramData\chocolatey\bin"),
    ):
        if candidate.exists():
            extra_dirs.append(str(candidate))

    existing_parts = [p for p in env.get("PATH", "").split(os.pathsep) if p]
    existing_lower = {os.path.normcase(os.path.normpath(p)) for p in existing_parts}

    merged = list(existing_parts)
    for d in extra_dirs:
        if not d or not os.path.isdir(d):
            continue
        norm = os.path.normcase(os.path.normpath(d))
        if norm not in existing_lower:
            merged.insert(0, d)
            existing_lower.add(norm)

    env["PATH"] = os.pathsep.join(merged)
    return env


def _find_npm(env: dict[str, str]) -> str | None:
    path_val = env.get("PATH", "")
    found = shutil.which("npm.cmd", path=path_val) or shutil.which("npm", path=path_val)
    if found:
        return found

    # Search nvm versions directory if present
    for nvm_root in (
        Path(env.get("APPDATA", "")) / "nvm",
        Path(env.get("LOCALAPPDATA", "")) / "nvm",
    ):
        if nvm_root.is_dir():
            for npm_file in sorted(nvm_root.glob("v*/npm.cmd"), reverse=True):
                env["PATH"] = str(npm_file.parent) + os.pathsep + env.get("PATH", "")
                return str(npm_file)
    return None


def _run_checked(cmd: list[str], cwd: Path, env: dict[str, str], step_label: str) -> None:
    _log(f"Running ({step_label}): {' '.join(cmd)} [cwd={cwd}]")
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.stdout is not None
    for raw_line in proc.stdout:
        line = raw_line.rstrip("\r\n")
        print(line, flush=True)
        try:
            with open(BUILD_LOG_PATH, "a", encoding="utf-8") as fh:
                fh.write(f"    {line}\n")
        except OSError:
            pass
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"{step_label} failed with exit code {ret}. See {BUILD_LOG_PATH}")


def _encode_png(width: int, height: int, rgba_rows: list[bytes]) -> bytes:
    """Encode raw RGBA scanlines into a valid PNG image using stdlib zlib/struct."""
    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    raw = b"".join(b"\x00" + row for row in rgba_rows)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw, 9))
        + _chunk(b"IEND", b"")
    )


def _point_in_hex(nx: float, ny: float, radius: float) -> bool:
    ax, ay = abs(nx), abs(ny)
    h = radius * math.sqrt(3.0) / 2.0
    if ax > h or ay > radius:
        return False
    return (radius * h - radius * ax * 0.5 - h * ay) >= 0.0


def _icon_sample(nx: float, ny: float) -> tuple[int, int, int, int]:
    """Colour at one point of the icon, which spans -1..1. Same mark as frontend_new/public/favicon.svg."""
    corner = 0.44
    dx, dy = max(abs(nx) - (1 - corner), 0.0), max(abs(ny) - (1 - corner), 0.0)
    if dx * dx + dy * dy > corner * corner:
        return 0, 0, 0, 0
    ring = _point_in_hex(nx, ny, 0.78) and not _point_in_hex(nx, ny, 0.62)
    if ring or _point_in_hex(nx, ny, 0.36):
        return 88, 224, 192, 255
    return 7, 25, 29, 255


def _render_joc_icon_png(size: int) -> bytes:
    steps = 3 if size > 64 else 5  # smooth edges, most of all in the small taskbar sizes
    offsets = [(i + 0.5) / steps for i in range(steps)]
    rows: list[bytes] = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            samples = [
                _icon_sample((x + ox) / size * 2 - 1, (y + oy) / size * 2 - 1) for oy in offsets for ox in offsets
            ]
            covered = [sample for sample in samples if sample[3]]
            if not covered:
                row.extend((0, 0, 0, 0))
                continue
            row.extend(round(sum(sample[i] for sample in covered) / len(covered)) for i in range(3))
            row.append(round(255 * len(covered) / len(samples)))
        rows.append(bytes(row))
    return _encode_png(size, size, rows)


def generate_ico(target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    sizes = [16, 24, 32, 48, 64, 256]
    png_blobs = [_render_joc_icon_png(sz) for sz in sizes]

    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + (16 * len(sizes))
    entries = []
    for sz, blob in zip(sizes, png_blobs):
        dim_byte = 0 if sz >= 256 else sz
        entries.append(
            struct.pack("<BBBBHHII", dim_byte, dim_byte, 0, 0, 1, 32, len(blob), offset)
        )
        offset += len(blob)

    target.write_bytes(header + b"".join(entries) + b"".join(png_blobs))
    _log(f"[1/4] Generated desktop icon -> {target}")


def _is_ui_built(folder: Path) -> bool:
    if str(BACKEND_DIR) not in sys.path:
        sys.path.append(str(BACKEND_DIR))
    from utils.frontend import is_ui_built

    return is_ui_built(folder)


def build_frontend(env: dict[str, str]) -> None:
    npm_cmd = _find_npm(env)
    if not npm_cmd:
        if _is_ui_built(BACKEND_FRONTEND_DIST):
            _log(
                f"[WARN] Node.js / npm not found on system; reusing existing bundle at {BACKEND_FRONTEND_DIST}"
            )
            return
        raise RuntimeError(
            "Node.js / npm could not be found. Install Node.js 18+ (https://nodejs.org) and re-run."
        )

    _log(f"[2/4] Found npm at: {npm_cmd}")
    vite_bin_win = FRONTEND_DIR / "node_modules" / ".bin" / "vite.cmd"
    vite_bin_nix = FRONTEND_DIR / "node_modules" / ".bin" / "vite"
    if not vite_bin_win.exists() and not vite_bin_nix.exists():
        _log("[2/4] Installing frontend dependencies (npm install --legacy-peer-deps)...")
        _run_checked(
            [npm_cmd, "install", "--legacy-peer-deps"],
            cwd=FRONTEND_DIR,
            env=env,
            step_label="npm install",
        )

    _log("[2/4] Building React production bundle (npm run build)...")
    ui_env = env.copy()
    ui_env["JOC_DESKTOP_BUILD"] = "1"
    _run_checked([npm_cmd, "run", "build"], cwd=FRONTEND_DIR, env=ui_env, step_label="npm run build")

    if not _is_ui_built(FRONTEND_BUILD_OUT):
        raise RuntimeError(f"Frontend build did not produce a complete UI in {FRONTEND_BUILD_OUT}")

    if BACKEND_FRONTEND_DIST.exists():
        shutil.rmtree(BACKEND_FRONTEND_DIST)
    shutil.copytree(FRONTEND_BUILD_OUT, BACKEND_FRONTEND_DIST)
    _log(f"[3/4] Synced frontend bundle -> {BACKEND_FRONTEND_DIST}")


def ensure_packaging_deps(auto_install: bool, env: dict[str, str]) -> None:
    missing: list[str] = []
    for mod_name, pkg_name in (
        ("fastapi", "fastapi"),
        ("uvicorn", "uvicorn"),
        ("psutil", "psutil"),
        ("pydantic", "pydantic"),
        ("websockets", "websockets"),
        ("PyInstaller", "pyinstaller"),
    ):
        try:
            __import__(mod_name)
        except ImportError:
            missing.append(pkg_name)

    if missing:
        if not auto_install:
            raise RuntimeError(
                f"Missing Python packages ({', '.join(missing)}). Run `pip install -r requirements.txt` or pass `--install-deps`."
            )
        _log(f"[*] Installing missing Python packages into {sys.executable}: {', '.join(missing)}")
        _run_checked(
            [sys.executable, "-m", "pip", "install", *missing],
            cwd=ROOT_DIR,
            env=env,
            step_label="pip install core dependencies",
        )

    try:
        __import__("webview")
    except ImportError:
        if auto_install:
            _log("[*] Installing pywebview for native desktop window...")
            try:
                _run_checked(
                    [sys.executable, "-m", "pip", "install", "pywebview"],
                    cwd=ROOT_DIR,
                    env=env,
                    step_label="pip install pywebview",
                )
            except Exception as exc:
                _log(f"[WARN] pywebview install failed ({exc}); desktop launcher will use Edge/Chrome --app window fallback.")


def verify_backend_preflight(env: dict[str, str]) -> None:
    """Import desktop_app & main and run one dry-run monitor tick before PyInstaller."""
    _log("[3.5/4] Running pre-flight backend import & pipeline check...")
    check_code = (
        "import os, sys; "
        "os.environ['JOC_DRY_RUN'] = 'true'; "
        f"sys.path.insert(0, r'{BACKEND_DIR}'); "
        "import desktop_app, main; "
        "from intelligence.report_engine import ReportEngine; "
        "from intelligence.tweaks.registry import get_all_tweaks; "
        "from security.security_engine import analyze_security; "
        "main.init_db(); "
        "main.monitor.run_once(); "
        "ReportEngine(main.monitor).generate_session_report(); "
        "sec = analyze_security(); "
        "assert 'network' in sec; "
        "assert len(get_all_tweaks()) >= 10, f'Expected >=10 tweaks, got {len(get_all_tweaks())}'; "
        "print('PREFLIGHT_OK: backend imports, monitor tick, report engine, security+network, and 10 tweaks verified.')"
    )
    _run_checked(
        [sys.executable, "-c", check_code],
        cwd=ROOT_DIR,
        env=env,
        step_label="Backend pre-flight check",
    )


def run_pyinstaller(onefile: bool, admin: bool, console: bool, env: dict[str, str]) -> Path:
    run_env = env.copy()
    run_env["JOC_BUILD_ONEFILE"] = "1" if onefile else "0"
    run_env["JOC_BUILD_ADMIN"] = "1" if admin else "0"
    run_env["JOC_BUILD_CONSOLE"] = "1" if console else "0"

    _log(
        f"[4/4] Packaging Windows executable via PyInstaller "
        f"(mode={'onefile' if onefile else 'onedir'}, uac_admin={admin})..."
    )
    _run_checked(
        [sys.executable, "-m", "PyInstaller", str(SPEC_PATH), "--noconfirm", "--clean"],
        cwd=ROOT_DIR,
        env=run_env,
        step_label="PyInstaller",
    )

    if onefile:
        return ROOT_DIR / "dist" / "JOC_Sentinel.exe"
    return ROOT_DIR / "dist" / "JOC_Sentinel" / "JOC_Sentinel.exe"


def main() -> int:
    try:
        BUILD_LOG_PATH.write_text("", encoding="utf-8")
    except OSError:
        pass

    parser = argparse.ArgumentParser(description="Build JOC_Sentinel Windows Desktop .exe")
    parser.add_argument("--onedir", action="store_true", help="Build fast-launching directory bundle instead of single .exe")
    parser.add_argument("--admin", action="store_true", help="Request Windows Administrator UAC elevation on launch")
    parser.add_argument("--console", action="store_true", help="Keep console window visible for debugging")
    parser.add_argument("--skip-ui", action="store_true", help="Skip `npm run build` and reuse existing backend/frontend_dist")
    parser.add_argument("--install-deps", action="store_true", help="Auto-install missing Python packages via pip")
    args = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")  # npm prints characters a redirected console cannot

    try:
        _log(f"Python executable: {sys.executable}")
        env = _build_repaired_env()

        generate_ico(ICON_PATH)

        if args.skip_ui:
            if not _is_ui_built(BACKEND_FRONTEND_DIST):
                raise RuntimeError(
                    "--skip-ui specified, but backend/frontend_dist has no complete UI. Run again without --skip-ui."
                )
            _log(f"[2-3/4] Reusing existing frontend bundle at {BACKEND_FRONTEND_DIST}")
        else:
            build_frontend(env)

        ensure_packaging_deps(auto_install=args.install_deps, env=env)
        verify_backend_preflight(env)
        exe_path = run_pyinstaller(onefile=not args.onedir, admin=args.admin, console=args.console, env=env)

        if exe_path.exists():
            size_mb = round(exe_path.stat().st_size / (1024 * 1024), 2)
            _log("=" * 60)
            _log(f"BUILD COMPLETE: {exe_path} ({size_mb} MB)")
            _log("=" * 60)
            return 0

        raise RuntimeError(f"Expected executable not found at {exe_path}")
    except Exception as exc:
        _log(f"[FATAL BUILD ERROR] {exc}")
        _log(traceback.format_exc())
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

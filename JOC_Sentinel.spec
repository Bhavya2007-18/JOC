# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build specification for JOC_Sentinel desktop executable."""

import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

SPEC_ROOT = Path(SPECPATH).resolve()
BACKEND_DIR = SPEC_ROOT / "backend"
FRONTEND_DIST = BACKEND_DIR / "frontend_dist"
ICON_FILE = BACKEND_DIR / "assets" / "joc.ico"
MEMORY_SEED = BACKEND_DIR / "training" / "learning" / "memory.json"

ONEFILE = os.environ.get("JOC_BUILD_ONEFILE", "1") == "1"
UAC_ADMIN = os.environ.get("JOC_BUILD_ADMIN", "0") == "1"
CONSOLE_MODE = os.environ.get("JOC_BUILD_CONSOLE", "0") == "1"


def _discover_backend_modules(root: Path) -> list[str]:
    skip_dirs = {
        "__pycache__",
        "tests",
        "test_sec",
        "test_store",
        "build",
        "dist",
        "frontend_dist",
        "venv",
        ".venv",
    }
    modules: list[str] = []
    for py_file in root.rglob("*.py"):
        rel = py_file.relative_to(root)
        if any(part in skip_dirs for part in rel.parts):
            continue
        stem = py_file.stem
        if stem.startswith(("test_", "temp_test_")) or stem == "conftest":
            continue
        parts = list(rel.with_suffix("").parts)
        if parts[-1] == "__init__":
            parts = parts[:-1]
        if parts and parts != ["desktop_app"]:
            modules.append(".".join(parts))
    return sorted(set(modules))


datas = []
if FRONTEND_DIST.exists():
    datas.append((str(FRONTEND_DIST), "frontend_dist"))
if MEMORY_SEED.exists():
    datas.append((str(MEMORY_SEED), "training/learning"))
if ICON_FILE.exists():
    datas.append((str(ICON_FILE), "assets"))

for pkg_data in ("webview", "clr_loader"):
    try:
        datas += collect_data_files(pkg_data)
    except Exception:
        pass

hiddenimports = _discover_backend_modules(BACKEND_DIR) + [
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.protocols.websockets.websockets_impl",
    "uvicorn.protocols.websockets.wsproto_impl",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "webview",
    "webview.platforms.edgechromium",
    "webview.platforms.winforms",
    "pynvml",
    "wmi",
    "pythoncom",
    "clr",
    "clr_loader",
]

excludes = [
    "pytest",
    "tkinter",
    "torch",
    "torchvision",
    "torchaudio",
    "scipy",
    "IPython",
    "notebook",
]

a = Analysis(
    [str(BACKEND_DIR / "desktop_app.py")],
    pathex=[str(BACKEND_DIR), str(SPEC_ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=sorted(set(hiddenimports)),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

icon_arg = str(ICON_FILE) if ICON_FILE.exists() else None

if ONEFILE:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name="JOC_Sentinel",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=True,
        upx_exclude=[],
        runtime_tmpdir=None,
        console=CONSOLE_MODE,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
        uac_admin=UAC_ADMIN,
        icon=icon_arg,
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="JOC_Sentinel",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=True,
        console=CONSOLE_MODE,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
        uac_admin=UAC_ADMIN,
        icon=icon_arg,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=True,
        upx_exclude=[],
        name="JOC_Sentinel",
    )

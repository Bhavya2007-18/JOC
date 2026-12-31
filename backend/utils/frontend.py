"""Find the built UI, and say what to do when there is none.

Uses only the standard library because ``build_desktop.py`` imports it too.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable, Optional

_ASSET_PATTERN = re.compile(r"""(?:src|href)=["']/(assets/[^"'?#]+)""")

UI_MISSING_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>JOC: build the UI first</title>
<style>
body { margin: 0; min-height: 100vh; display: grid; place-items: center; background: #06080d; color: #e4e4e7; font: 16px/1.6 system-ui, sans-serif; }
main { max-width: 34rem; padding: 2rem; }
pre { padding: 1rem; background: #18181b; border-radius: .5rem; overflow-x: auto; }
</style>
</head>
<body>
<main>
<h1>Build the UI first</h1>
<p>JOC's server is running, but its UI has not been built yet. In the project folder, run:</p>
<pre>cd frontend_new
npm install
npm run build</pre>
<p>Then restart JOC and reload this page.</p>
</main>
</body>
</html>
"""


def is_ui_built(folder: Path) -> bool:
    """True when index.html and every script and stylesheet it loads are there."""
    try:
        html = (folder / "index.html").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    assets = _ASSET_PATTERN.findall(html)
    return bool(assets) and all((folder / asset).is_file() for asset in assets)


def find_ui(folders: Iterable[Path]) -> Optional[Path]:
    return next((folder for folder in folders if is_ui_built(folder)), None)

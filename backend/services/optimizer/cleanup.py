import gc
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from utils.execution_context import ExecutionContext
from utils.logger import get_logger
from intelligence.action_store import ActionStore, ActionRecord
from intelligence.models import ActionType

logger = get_logger("optimizer.cleanup")
_action_store = ActionStore()


def _log_cleanup_action(result: Dict[str, Any], parameters: Dict[str, Any]) -> str:
    action_id = f"cleanup-{int(result['timestamp'] * 1000)}"
    record = ActionRecord(
        action_id=action_id,
        action_type=ActionType.SYSTEM_TWEAK,
        target="cleanup",
        timestamp=result["timestamp"],
        status="completed" if result["success"] else "failed",
        reversible=False,
        result=result,
        parameters=parameters,
    )
    _action_store.add_action(record)
    return action_id


def _collect_safe_cache_dirs() -> List[Path]:
    home = Path.home()
    candidates = [
        home / ".joc" / "cache",
        home / ".cache" / "joc",
    ]
    existing = [path for path in candidates if path.exists()]
    return existing


# Files touched recently are likely in use by an installer, editor or running app.
MIN_TEMP_AGE_SECONDS = 24 * 3600


# Unpacked files of a running PyInstaller app (JOC's own exe included). They look old
# while the app is still using them.
_IN_USE_PREFIX = "_mei"


def _is_stale(stat: os.stat_result, now: float) -> bool:
    return now - max(stat.st_mtime, stat.st_ctime) >= MIN_TEMP_AGE_SECONDS


def _clean_directory(directory: str, dry_run: bool, now: float) -> int:
    freed = 0
    try:
        # On Windows scandir already carries size and dates, so no per-file lookups.
        with os.scandir(directory) as iterator:
            entries = list(iterator)
    except OSError:
        return 0

    for entry in entries:
        try:
            stat = entry.stat(follow_symlinks=False)
            is_directory = entry.is_dir(follow_symlinks=False)
            # Links and junctions can lead out of the temp folder.
            if entry.is_symlink() or getattr(stat, "st_reparse_tag", 0):
                continue

            if is_directory:
                if entry.name.lower().startswith(_IN_USE_PREFIX):
                    continue
                freed += _clean_directory(entry.path, dry_run, now)
                if not dry_run and _is_stale(stat, now):
                    os.rmdir(entry.path)  # fails, harmlessly, unless empty
            elif _is_stale(stat, now):
                if not dry_run:
                    os.unlink(entry.path)
                freed += stat.st_size
        except OSError:
            continue  # locked or already gone
    return freed


def _cleanup_path(path: Path, dry_run: bool) -> Tuple[int, bool]:
    """Delete files untouched for a day, then any folders that end up empty."""
    return _clean_directory(str(path), dry_run, time.time()), dry_run


def run_cleanup(context: Optional[ExecutionContext] = None, dry_run: Optional[bool] = None) -> Dict[str, Any]:
    if context is None:
        context = ExecutionContext.from_request(dry_run=dry_run)
    
    effective_dry_run = context.simulated
    temp_dir = Path(tempfile.gettempdir())
    cache_dirs = _collect_safe_cache_dirs()

    items: List[Dict[str, Any]] = []
    total_freed = 0

    temp_freed, temp_sim = _cleanup_path(temp_dir, dry_run=effective_dry_run)
    items.append(
        {
            "path": str(temp_dir),
            "bytes_freed": int(temp_freed),
            "simulated": temp_sim or effective_dry_run,
        }
    )
    total_freed += int(temp_freed)

    for cache_dir in cache_dirs:
        freed, sim = _cleanup_path(cache_dir, dry_run=effective_dry_run)
        items.append(
            {
                "path": str(cache_dir),
                "bytes_freed": int(freed),
                "simulated": sim or effective_dry_run,
            }
        )
        total_freed += int(freed)

    before_gc = gc.get_stats()
    gc.collect()
    after_gc = gc.get_stats()

    risk = "low"
    confidence = 0.8
    if not effective_dry_run and total_freed > 0:
        risk = "medium"
        confidence = 0.85

    result = {
        "success": True,
        "message": "Cleanup completed" if not effective_dry_run else "Dry-run: cleanup simulated",
        "dry_run": effective_dry_run,
        "total_bytes_freed": int(total_freed),
        "items": items,
        "gc_before": before_gc,
        "gc_after": after_gc,
        "timestamp": time.time(),
        "risk": risk,
        "confidence": confidence,
    }

    _log_cleanup_action(result, {"dry_run": effective_dry_run})

    context.log_action("run_cleanup", {"total_bytes_freed": total_freed, "items_count": len(items)})

    return result

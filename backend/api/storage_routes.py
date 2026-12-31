from typing import List, Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from storage.breakdown import get_category_breakdown
from storage.cleanup import delete_paths, extract_cleanup_paths, resolve_selection
from storage.cold_files import find_cold_files
from storage.duplicate_finder import find_duplicates
from storage.junk_cleaner import get_junk_files
from storage.scanner import scan
from storage.suggestions import generate_full_suggestions
from utils.execution_context import ExecutionContext

router = APIRouter()

SCAN_TIME_BUDGET_SECONDS = 25.0
DUPLICATE_TIME_BUDGET_SECONDS = 25.0
DUPLICATE_MIN_SIZE_BYTES = 1024 * 1024
# Longest list sent to the UI; totals always cover everything found.
MAX_LISTED_FILES = 500

LAST_ANALYSIS = {
    "junk": {"junk_files": [], "total_junk_size": 0, "readable_size": "0 B"},
    "duplicates": {"duplicates": [], "total_duplicate_size": 0, "readable_size": "0 B"},
    "cold": {"cold_files": [], "total_cold_size": 0, "readable_size": "0 B", "threshold_days": 60},
}


class CleanupRequest(BaseModel):
    type: Literal["junk", "duplicates", "cold"]
    confirm: bool = False
    dry_run: Optional[bool] = None  # None -> JOC_DRY_RUN default
    # Files the user picked. Required to delete anything; must come from the last scan.
    paths: Optional[List[str]] = None


def _strip_internal_fields(file_record: dict) -> dict:
    return {key: value for key, value in file_record.items() if key != "path_lower"}


@router.get("/scan")
def scan_files(path: str = "C:/Users", max_files: int = 200_000, cold_days: int = 60):
    result = scan(path, max_files=max_files, time_budget=SCAN_TIME_BUDGET_SECONDS)
    files = result["files"]

    breakdown = get_category_breakdown(files)
    junk = get_junk_files(files)
    duplicates = find_duplicates(
        files,
        min_size=DUPLICATE_MIN_SIZE_BYTES,
        time_budget=DUPLICATE_TIME_BUDGET_SECONDS,
    )
    cold = find_cold_files(files, days=cold_days)
    suggestions = generate_full_suggestions(
        files,
        junk=junk,
        duplicates=duplicates,
        cold=cold,
        cold_days=cold_days,
    )

    LAST_ANALYSIS["junk"] = junk
    LAST_ANALYSIS["duplicates"] = duplicates
    LAST_ANALYSIS["cold"] = cold

    public_files = [_strip_internal_fields(file_record) for file_record in files[:50]]
    public_junk_files = [_strip_internal_fields(file_record) for file_record in junk["junk_files"][:MAX_LISTED_FILES]]
    public_cold_files = [_strip_internal_fields(file_record) for file_record in cold["cold_files"][:MAX_LISTED_FILES]]

    return {
        "summary": {
            "total_files": result["total_files"],
            "scan_time": result["scan_time"],
            "scanned_bytes": sum(file_record["raw_size"] for file_record in files),
            "truncated": result["truncated"] or duplicates["truncated"],
        },
        "files": public_files,
        "category_breakdown": breakdown,
        "junk": {
            "junk_files": public_junk_files,
            "count": len(junk["junk_files"]),
            "total_junk_size": junk["total_junk_size"],
            "readable_size": junk["readable_size"],
        },
        "duplicates": {
            **duplicates,
            "duplicates": duplicates["duplicates"][:MAX_LISTED_FILES],
            "count": len(duplicates["duplicates"]),
        },
        "cold_files": {
            "cold_files": public_cold_files,
            "count": len(cold["cold_files"]),
            "total_cold_size": cold["total_cold_size"],
            "readable_size": cold["readable_size"],
            "threshold_days": cold["threshold_days"],
        },
        "suggestions": suggestions,
    }


@router.post("/cleanup")
def cleanup_files(payload: CleanupRequest):
    """Preview cleanup candidates, or move user-selected files to the Recycle Bin."""
    context = ExecutionContext.from_request(dry_run=payload.dry_run)
    duplicates = LAST_ANALYSIS["duplicates"]
    candidates = extract_cleanup_paths(payload.type, LAST_ANALYSIS["junk"], duplicates, LAST_ANALYSIS["cold"])

    if not context.simulated:
        if not payload.confirm:
            raise HTTPException(status_code=400, detail="Confirmation required")
        if not payload.paths:
            raise HTTPException(status_code=400, detail="Select the files to delete")

    selection = candidates
    if payload.paths is not None:
        try:
            selection = resolve_selection(payload.type, payload.paths, candidates, duplicates)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    if context.simulated:
        result = {"deleted": [], "failed": [], "total_deleted": 0, "total_failed": 0}
        result["preview"] = {"type": payload.type, "total_files": len(selection), "paths": selection}
    else:
        result = delete_paths(selection)

    result["dry_run"] = context.simulated
    result["risk"] = "low" if payload.type == "junk" else "medium"
    return result


@router.get("/storage/analysis")
def storage_analysis(path: str = "C:/Users", max_files: int = 200_000, cold_days: int = 60):
    scan_result = scan_files(path=path, max_files=max_files, cold_days=cold_days)
    junk = scan_result.get("junk", {})
    suggestions = scan_result.get("suggestions", [])

    return {
        "junk_files": junk.get("readable_size", "0 B"),
        "large_files": [],
        "suggestions": suggestions,
    }

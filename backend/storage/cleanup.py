"""Cleanup helpers for removing files from analysis outputs."""

import os

from utils.recycle_bin import send_to_recycle_bin


def extract_cleanup_paths(cleanup_type: str, junk: dict, duplicates: dict, cold: dict) -> list[str]:
    """Extract deletable file paths from existing analysis outputs."""
    paths = []

    if cleanup_type == "junk":
        for file_record in junk.get("junk_files", []):
            file_path = str(file_record.get("path", ""))
            if file_path:
                paths.append(file_path)

    elif cleanup_type == "cold":
        for file_record in cold.get("cold_files", []):
            file_path = str(file_record.get("path", ""))
            if file_path:
                paths.append(file_path)

    elif cleanup_type == "duplicates":
        for group in duplicates.get("duplicates", []):
            group_files = [str(path) for path in group.get("files", []) if str(path)]
            if len(group_files) <= 1:
                continue
            # Every copy is a candidate; resolve_selection() keeps at least one.
            paths.extend(group_files)

    deduped_paths = []
    seen = set()
    for file_path in paths:
        if file_path in seen:
            continue
        seen.add(file_path)
        deduped_paths.append(file_path)

    return deduped_paths


def resolve_selection(cleanup_type: str, selected: list[str], candidates: list[str], duplicates: dict) -> list[str]:
    """Validate the files a user picked against the last scan.

    Raises ValueError if a path was not offered by the scan, or if the selection
    would remove the last remaining copy of a duplicated file.
    """
    offered = set(candidates)
    chosen = list(dict.fromkeys(selected))
    if any(path not in offered for path in chosen):
        raise ValueError("Selection contains files that were not found by the last scan. Scan again.")

    if cleanup_type == "duplicates":
        chosen_set = set(chosen)
        for group in duplicates.get("duplicates", []):
            group_files = [str(path) for path in group.get("files", [])]
            if not chosen_set.intersection(group_files):
                continue
            if not any(path not in chosen_set and os.path.isfile(path) for path in group_files):
                raise ValueError("At least one copy of each duplicated file must be kept.")

    return chosen


def delete_paths(file_paths: list[str]) -> dict:
    """Move the given files to the Recycle Bin. Never recurses into folders."""
    deleted = []
    failed = []

    for file_path in file_paths:
        try:
            recycled = send_to_recycle_bin(file_path)
        except OSError:
            recycled = False
        (deleted if recycled else failed).append(file_path)

    return {
        "deleted": deleted,
        "failed": failed,
        "total_deleted": len(deleted),
        "total_failed": len(failed),
    }

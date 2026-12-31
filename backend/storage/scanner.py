"""Filesystem scanner for storage intelligence phase 1."""

import os
import time
from collections import deque
from typing import Optional

from .store_utils import bytes_to_human, get_file_category, is_app_managed_folder, is_safe_path


# Set by Windows on files whose content only exists in the cloud (e.g. OneDrive).
_CLOUD_ONLY_ATTRIBUTES = 0x1000 | 0x40000 | 0x400000


# Set in the reparse tag of symlinks and junctions, but not of OneDrive folders.
_NAME_SURROGATE = 0x20000000


def _is_link(entry: os.DirEntry, stat_result: os.stat_result) -> bool:
	"""Links show the same file under a second path, which must not look like a copy."""
	return entry.is_symlink() or bool(getattr(stat_result, "st_reparse_tag", 0) & _NAME_SURROGATE)


def _result(files: list, start_time: float, truncated: bool) -> dict:
	files.sort(key=lambda file_record: file_record["raw_size"], reverse=True)
	return {
		"files": files,
		"total_files": len(files),
		"scan_time": time.time() - start_time,
		"truncated": truncated,
	}


def scan(path: str, max_files: int = 5000, time_budget: Optional[float] = None) -> dict:
	"""Scan a directory and return metadata for discovered files.

	Stops at ``max_files`` or after ``time_budget`` seconds and reports that
	through ``truncated``.
	"""
	start_time = time.time()
	files = []

	if max_files <= 0 or not is_safe_path(path):
		return _result(files, start_time, truncated=False)

	pending = deque([path])
	while pending:
		if time_budget is not None and time.time() - start_time > time_budget:
			return _result(files, start_time, truncated=True)

		try:
			# On Windows the listing already carries size and dates, so no per-file lookups.
			with os.scandir(pending.pop()) as iterator:
				entries = list(iterator)
		except OSError:
			continue

		for entry in entries:
			try:
				stat_result = entry.stat(follow_symlinks=False)
				is_directory = entry.is_dir(follow_symlinks=False)
				if _is_link(entry, stat_result):
					continue
			except OSError:
				continue

			if is_directory:
				if not is_safe_path(entry.path):
					continue
				# App folders are huge; visit them last so limits never hide the user's own files.
				if is_app_managed_folder(entry.name):
					pending.appendleft(entry.path)
				else:
					pending.append(entry.path)
				continue

			if len(files) >= max_files:
				return _result(files, start_time, truncated=True)

			extension = os.path.splitext(entry.name)[1].lower()
			files.append(
				{
					"path": entry.path,
					"path_lower": entry.path.lower(),
					"name": entry.name,
					"size": bytes_to_human(int(stat_result.st_size)),
					"raw_size": int(stat_result.st_size),
					"extension": extension,
					"category": get_file_category(extension),
					"modified_time": float(stat_result.st_mtime),
					"cloud_only": bool(getattr(stat_result, "st_file_attributes", 0) & _CLOUD_ONLY_ATTRIBUTES),
				}
			)

	return _result(files, start_time, truncated=False)

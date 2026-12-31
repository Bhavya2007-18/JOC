"""Junk file detection helpers."""

import time

from .store_utils import bytes_to_human


JUNK_EXTENSIONS = {".tmp", ".log", ".cache"}
# Folder names only count as junk inside AppData; "Documents/cache" is the user's own.
JUNK_FOLDERS = ("/temp/", "/cache/")
MIN_JUNK_AGE_SECONDS = 24 * 3600


def get_junk_files(files: list) -> dict:
	"""Return junk files untouched for a day and their total reclaimable size."""
	newest_allowed = time.time() - MIN_JUNK_AGE_SECONDS
	junk_files = []
	total_junk_size = 0

	for file_record in files:
		if float(file_record.get("modified_time", 0.0) or 0.0) > newest_allowed:
			continue

		extension = str(file_record.get("extension", "")).lower()
		path = str(file_record.get("path_lower") or file_record.get("path", "")).lower().replace("\\", "/")
		in_app_temp = "/appdata/" in path and any(folder in path for folder in JUNK_FOLDERS)

		if extension not in JUNK_EXTENSIONS and not in_app_temp:
			continue

		junk_files.append(file_record)
		total_junk_size += int(file_record.get("raw_size", 0) or 0)

	junk_files.sort(key=lambda file_record: int(file_record.get("raw_size", 0) or 0), reverse=True)

	return {
		"junk_files": junk_files,
		"total_junk_size": total_junk_size,
		"readable_size": bytes_to_human(total_junk_size),
	}

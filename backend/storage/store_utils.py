"""Utility helpers for storage scanning."""

import os


VIDEO_EXTENSIONS = {"mp4", "mkv", "avi", "mov", "wmv", "flv", "webm", "m4v"}
IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "gif", "bmp", "webp", "svg", "tiff"}
DOCUMENT_EXTENSIONS = {"pdf", "doc", "docx", "txt", "ppt", "pptx", "xls", "xlsx", "csv", "md"}
AUDIO_EXTENSIONS = {"mp3", "wav", "aac", "flac", "ogg", "m4a", "wma"}
ARCHIVE_EXTENSIONS = {"zip", "rar", "7z", "tar", "gz", "bz2", "xz"}


def bytes_to_human(size: int) -> str:
	"""Convert bytes to a readable KB/MB/GB string."""
	if size < 0:
		size = 0

	units = ["B", "KB", "MB", "GB", "TB"]
	value = float(size)
	unit_index = 0

	while value >= 1024 and unit_index < len(units) - 1:
		value /= 1024
		unit_index += 1

	if unit_index == 0:
		return f"{int(value)} {units[unit_index]}"
	return f"{value:.2f} {units[unit_index]}"


def get_file_category(extension: str) -> str:
	"""Map a file extension to a high-level category."""
	ext = extension.lower().strip()
	if ext.startswith("."):
		ext = ext[1:]

	if ext in VIDEO_EXTENSIONS:
		return "video"
	if ext in IMAGE_EXTENSIONS:
		return "image"
	if ext in DOCUMENT_EXTENSIONS:
		return "document"
	if ext in AUDIO_EXTENSIONS:
		return "audio"
	if ext in ARCHIVE_EXTENSIONS:
		return "archive"
	return "other"


# Top-level folders that belong to Windows on any drive.
_SYSTEM_ROOT_FOLDERS = {
	"windows",
	"program files",
	"program files (x86)",
	"programdata",
	"$recycle.bin",
	"system volume information",
}

# Never scanned at all: credentials and version-control internals.
_SENSITIVE_FOLDERS = {".git", ".svn", ".hg", ".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker"}

# Owned by an application or package manager. Old or identical files here are normal,
# and removing them breaks the software, so they are never "cold" or "duplicate".
_APP_MANAGED_FOLDERS = {
	"appdata",
	"node_modules",
	"site-packages",
	"venv",
	".venv",
	".nuget",
	".m2",
	".gradle",
	".cargo",
	".rustup",
	".vscode",
	".cache",
	".bun",
	".npm",
	".pnpm-store",
	".yarn",
	".conda",
}


def _path_parts(path: str) -> list[str]:
	return [part for part in path.lower().replace("\\", "/").split("/") if part]


def is_app_managed_folder(name: str) -> bool:
	return name.lower() in _APP_MANAGED_FOLDERS


def is_app_managed_path(path: str) -> bool:
	"""True if the file lives in a folder managed by an app or package manager."""
	return any(part in _APP_MANAGED_FOLDERS for part in _path_parts(path)[:-1])


def is_safe_path(path: str) -> bool:
	"""False for Windows system folders and for folders holding credentials or VCS data."""
	try:
		_, tail = os.path.splitdrive(os.path.abspath(path))
	except (OSError, ValueError):
		return False

	parts = _path_parts(tail)
	if parts and parts[0] in _SYSTEM_ROOT_FOLDERS:
		return False
	return not any(part in _SENSITIVE_FOLDERS for part in parts)

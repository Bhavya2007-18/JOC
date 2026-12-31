from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
from dataclasses import asdict
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

from .models import ActionRecord, ActionType

logger = logging.getLogger(__name__)


MAX_STORED_ACTIONS = 500


class _History:
	"""Actions of one file, shared by every ActionStore that uses it."""

	def __init__(self) -> None:
		self.lock = threading.RLock()
		self.actions: List[ActionRecord] = []
		self.loaded = False


_histories: Dict[Path, _History] = {}
_histories_lock = threading.Lock()


class ActionStore:
	def __init__(self) -> None:
		from utils.paths import get_persistent_path
		self._file_path = get_persistent_path("action_history.json", "intelligence")
		with _histories_lock:
			self._history = _histories.setdefault(self._file_path, _History())
		with self._history.lock:
			if not self._history.loaded:
				self._history.actions = self._load_history()
				self._history.loaded = True

	def add_action(self, action_record: ActionRecord) -> None:
		with self._history.lock:
			self._history.actions.append(action_record)
			del self._history.actions[:-MAX_STORED_ACTIONS]
			self._save_history()
		self._log_to_timeline(action_record)

	def get_all_actions(self) -> List[ActionRecord]:
		with self._history.lock:
			return list(self._history.actions)

	def get_action_by_id(self, action_id: str) -> Optional[ActionRecord]:
		return next((action for action in self.get_all_actions() if action.action_id == action_id), None)

	@staticmethod
	def _log_to_timeline(action: ActionRecord) -> None:
		from storage.db import log_timeline_event

		simulated = bool(action.result.get("simulated") or action.result.get("dry_run"))
		failed = action.status in {"failed", "error", "blocked"}
		label = action.action_type.value.replace("_", " ")
		prefix = "Simulated " if simulated else ""
		payload = action.result if action.target == "thermal_guard" else {
			"action_id": action.action_id,
			"action": action.action_type.value,
			"target": action.target,
			"name": action.result.get("name"),
			"operation": action.parameters.get("action"),
			"undo": "reverted_action_id" in action.parameters,
		}
		try:
			log_timeline_event(
				"action",
				"warning" if failed or action.target == "thermal_guard" else "success",
				f"{prefix}{label}: {action.target}{' failed' if failed else ''}",
				payload,
			)
		except sqlite3.Error as exc:
			logger.warning("Could not log action to timeline: %s", exc)

	def _load_history(self) -> List[ActionRecord]:
		try:
			raw_data = json.loads(self._file_path.read_text(encoding="utf-8"))
		except (OSError, ValueError):
			return []
		if not isinstance(raw_data, list):
			return []
		records = (self._deserialize_action_record(item) for item in raw_data)
		return [record for record in records if record is not None]

	def _save_history(self) -> None:
		serialized = [self._serialize_action_record(action) for action in self._history.actions]
		temporary = self._file_path.with_suffix(".tmp")
		try:
			# Write aside and swap, so a crash never leaves half a file.
			temporary.write_text(json.dumps(serialized, indent=2), encoding="utf-8")
			os.replace(temporary, self._file_path)
		except OSError as exc:
			logger.warning("Could not save action history: %s", exc)

	def _serialize_action_record(self, action_record: ActionRecord) -> Dict[str, Any]:
		return self._serialize_value(asdict(action_record))

	def _serialize_value(self, value: Any) -> Any:
		if isinstance(value, Enum):
			return value.value
		if isinstance(value, dict):
			return {str(key): self._serialize_value(item) for key, item in value.items()}
		if isinstance(value, list):
			return [self._serialize_value(item) for item in value]
		return value

	def _deserialize_action_record(self, raw_action: Any) -> Optional[ActionRecord]:
		if not isinstance(raw_action, dict):
			return None

		try:
			return ActionRecord(
				action_id=str(raw_action["action_id"]),
				action_type=ActionType(raw_action["action_type"]),
				target=str(raw_action["target"]),
				timestamp=float(raw_action["timestamp"]),
				status=str(raw_action["status"]),
				reversible=bool(raw_action["reversible"]),
				result=raw_action.get("result", {}) if isinstance(raw_action.get("result", {}), dict) else {},
				parameters=raw_action.get("parameters", {})
				if isinstance(raw_action.get("parameters", {}), dict)
				else {},
			)
		except (KeyError, TypeError, ValueError):
			return None

"""Operation history recording, result saving and loading."""
from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Dict, List

import pandas as pd

HISTORY_FILE_NAME = "history.json"
RESULT_DIR_NAME = "results"


@dataclass
class HistoryEntry:
    operation_type: str
    timestamp: str
    result_path: str


def _read_sessions(path: str) -> Dict[str, list]:
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {}
    sessions = payload.get("sessions", {}) if isinstance(payload, dict) else {}
    return sessions if isinstance(sessions, dict) else {}


class OperationHistory:
    """Keeps the operation history of the current session and persists it to disk."""

    def __init__(self, output_dir: str = "output") -> None:
        self.session_id = f"{datetime.now():%Y%m%d%H%M%S}-{uuid.uuid4().hex[:6]}"
        self.output_dir = output_dir
        self.entries: List[HistoryEntry] = []

    @property
    def history_file(self) -> str:
        return os.path.join(self.output_dir, HISTORY_FILE_NAME)

    @property
    def result_dir(self) -> str:
        return os.path.join(self.output_dir, RESULT_DIR_NAME)

    def record(self, operation_type: str, result_path: str = "") -> HistoryEntry:
        entry = HistoryEntry(
            operation_type=operation_type,
            timestamp=datetime.now().isoformat(timespec="seconds"),
            result_path=result_path,
        )
        self.entries.append(entry)
        self.save_index()
        return entry

    def save_index(self) -> None:
        os.makedirs(self.output_dir, exist_ok=True)
        sessions = _read_sessions(self.history_file)
        sessions[self.session_id] = [asdict(e) for e in self.entries]
        with open(self.history_file, "w", encoding="utf-8") as handle:
            json.dump({"sessions": sessions}, handle, ensure_ascii=False, indent=2)

    def load_index(self, path: Optional_str = None) -> Dict[str, List[HistoryEntry]]:
        """Load all recorded sessions from the history file."""
        target = path or self.history_file
        if not os.path.isfile(target):
            raise FileNotFoundError(f"历史记录文件不存在: {target}")
        sessions = _read_sessions(target)
        result: Dict[str, List[HistoryEntry]] = {}
        for sid, items in sessions.items():
            result[sid] = [
                HistoryEntry(
                    operation_type=str(item.get("operation_type", "")),
                    timestamp=str(item.get("timestamp", "")),
                    result_path=str(item.get("result_path", "")),
                )
                for item in items
            ]
        return result

    def save_result(self, df: pd.DataFrame, operation_type: str) -> HistoryEntry:
        """Save a result table as an Excel file and record it in the history."""
        os.makedirs(self.result_dir, exist_ok=True)
        safe_op = re.sub(r'[\\/:*?"<>|\s]+', "_", operation_type)
        stamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
        path = os.path.join(self.result_dir, f"{stamp}_{safe_op}.xlsx")
        df.to_excel(path, sheet_name="Result", index=False)
        return self.record(operation_type, os.path.abspath(path))

    @staticmethod
    def load_result(path: str) -> pd.DataFrame:
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史结果文件不存在: {path}")
        return pd.read_excel(path)

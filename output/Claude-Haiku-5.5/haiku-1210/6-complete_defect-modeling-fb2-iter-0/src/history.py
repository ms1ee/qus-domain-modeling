"""Operation history management, history persistence and historical result files."""
import json
import os
import re
from datetime import datetime

import pandas as pd

from data_io import export_workbook
from models import HistoryEntry


class OperationHistory:
    """Keeps the most recent operation records (bounded by max_entries)."""

    def __init__(self, max_entries=100):
        if not isinstance(max_entries, int) or max_entries < 1:
            raise ValueError("历史记录上限必须为正整数。")
        self.max_entries = max_entries
        self._entries = []

    def add(self, operation_type, result_path=""):
        entry = HistoryEntry(datetime.now(), operation_type, result_path or "")
        self._entries.append(entry)
        self._trim()
        return entry

    def _trim(self):
        overflow = len(self._entries) - self.max_entries
        if overflow > 0:
            del self._entries[:overflow]

    def entries(self):
        return list(self._entries)

    def __len__(self):
        return len(self._entries)

    def clear(self):
        self._entries = []

    def save(self, path):
        """Save history records to a JSON file."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        payload = {
            "max_entries": self.max_entries,
            "entries": [
                {
                    "timestamp": entry.timestamp.isoformat(timespec="seconds"),
                    "operation_type": entry.operation_type,
                    "result_path": entry.result_path,
                }
                for entry in self._entries
            ],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return path

    def load(self, path):
        """Load history records from a JSON file, replacing current records."""
        if not os.path.isfile(path):
            raise ValueError(f"历史文件不存在：{path}")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError("历史文件格式错误，无法解析。") from exc
        items = payload.get("entries") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            raise ValueError("历史文件内容无效。")
        loaded = []
        for item in items:
            try:
                loaded.append(HistoryEntry(
                    datetime.fromisoformat(item["timestamp"]),
                    str(item["operation_type"]),
                    str(item.get("result_path", "")),
                ))
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError("历史文件中存在无效记录。") from exc
        self._entries = loaded
        self._trim()
        return len(self._entries)


def save_result(df, directory, operation_type):
    """Save an operation result as an .xlsx file and return its path."""
    os.makedirs(directory, exist_ok=True)
    safe_type = re.sub(r'[\\/:*?"<>|\s]+', "_", operation_type).strip("_") or "结果"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path = os.path.join(directory, f"{safe_type}_{stamp}.xlsx")
    export_workbook({"结果": df}, path)
    return path


def load_result(path):
    """Load a historical result file into a DataFrame."""
    if not os.path.isfile(path):
        raise ValueError(f"结果文件不存在：{path}")
    return pd.read_excel(path, sheet_name=0, engine="openpyxl")

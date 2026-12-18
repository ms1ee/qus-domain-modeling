"""Session state, operation history management and result formatting."""

from __future__ import annotations

import json
import math
from datetime import datetime

import numpy as np
import pandas as pd

from src import data_import

MAX_RESULT_CHARS = 5000


def to_jsonable(obj):
    """Recursively convert objects to JSON-compatible Python types."""
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    if obj is None or isinstance(obj, (bool, str)):
        return obj
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        value = float(obj)
        return None if math.isnan(value) else value
    return str(obj)


def format_result(obj, max_chars: int = MAX_RESULT_CHARS) -> str:
    """Render a result object (DataFrame, dict, list, text) as display text."""
    if obj is None:
        return ""
    if isinstance(obj, pd.DataFrame):
        text = obj.head(50).to_string()
    elif isinstance(obj, (dict, list)):
        text = json.dumps(to_jsonable(obj), ensure_ascii=False, indent=2)
    else:
        text = str(obj)
    return text[:max_chars]


class Session:
    """Holds the loaded workbooks, working data, formatting rules and operation history."""

    def __init__(self):
        self.file_path: str | None = None
        self.originals: dict[str, pd.DataFrame] = {}
        self.working: dict[str, pd.DataFrame] = {}
        self.current_sheet: str | None = None
        self.format_config: dict = {}
        self.history: list[dict] = []
        self._next_id = 1

    @property
    def df(self) -> pd.DataFrame | None:
        if self.current_sheet is None:
            return None
        return self.working.get(self.current_sheet)

    def set_df(self, df: pd.DataFrame) -> None:
        if self.current_sheet is None:
            raise ValueError("尚未选择工作表。")
        self.working[self.current_sheet] = df

    def load_sheets(self, path: str, names: list[str]) -> None:
        data = data_import.read_sheets(path, names)
        self.file_path = path
        self.originals = {name: df.copy() for name, df in data.items()}
        self.working = {name: df.copy() for name, df in data.items()}
        self.current_sheet = names[0]

    def reload_current(self) -> None:
        if self.current_sheet is None or self.current_sheet not in self.originals:
            raise ValueError("没有可重新加载的原始数据。")
        self.working[self.current_sheet] = self.originals[self.current_sheet].copy()

    def add_history(self, operation: str, summary: str, result_text: str = "") -> None:
        self.history.append({
            "id": self._next_id,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result": (result_text or "")[:MAX_RESULT_CHARS],
        })
        self._next_id += 1

    def clear_history(self) -> None:
        self.history = []

    def save_history(self, path: str) -> str:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(to_jsonable(self.history), fh, ensure_ascii=False, indent=2)
        return path

    def load_history(self, path: str) -> int:
        """Load history entries from a JSON file and append them. Returns the number loaded."""
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"无法读取历史记录文件：{exc}") from exc
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式不正确。")
        for item in data:
            if not isinstance(item, dict) or "operation" not in item:
                raise ValueError("历史记录文件格式不正确。")
        for item in data:
            self.add_history(
                str(item.get("operation", "")),
                str(item.get("summary", "")),
                str(item.get("result", "") or ""),
            )
            if "time" in item:
                self.history[-1]["time"] = str(item["time"])
        return len(data)

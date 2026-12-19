"""Operation history: saving, indexing, loading and listing of historical results."""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd

HISTORY_INDEX_NAME = "history_index.json"


@dataclass
class HistoryEntry:
    timestamp: datetime
    operation_type: str
    result_file_path: str
    source_file: str = ""


def _jsonable(obj):
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, np.generic):
        obj = obj.item()
    if isinstance(obj, float) and math.isnan(obj):
        return None
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    return str(obj)


class HistoryManager:
    """Stores operation results under output_dir and maintains an index file."""

    def __init__(self, output_dir: str) -> None:
        self.output_dir = os.path.abspath(output_dir)
        os.makedirs(self.output_dir, exist_ok=True)
        self.index_path = os.path.join(self.output_dir, HISTORY_INDEX_NAME)
        self.entries: list[HistoryEntry] = self._load_index()

    def _load_index(self) -> list[HistoryEntry]:
        if not os.path.isfile(self.index_path):
            return []
        try:
            with open(self.index_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            return [
                HistoryEntry(
                    timestamp=datetime.fromisoformat(item["timestamp"]),
                    operation_type=item["operation_type"],
                    result_file_path=item["result_file_path"],
                    source_file=item.get("source_file", ""),
                )
                for item in raw
            ]
        except (OSError, ValueError, KeyError, TypeError):
            return []

    def _save_index(self) -> None:
        data = [
            {
                "timestamp": e.timestamp.isoformat(),
                "operation_type": e.operation_type,
                "result_file_path": e.result_file_path,
                "source_file": e.source_file,
            }
            for e in self.entries
        ]
        with open(self.index_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def save_result(self, operation_type: str, result, source_file: str = "") -> HistoryEntry:
        """Save a DataFrame (as xlsx) or dict (as json) and record it in history."""
        now = datetime.now()
        base = f"result_{now:%Y%m%d_%H%M%S_%f}_{len(self.entries) + 1}"
        if isinstance(result, pd.DataFrame):
            path = os.path.join(self.output_dir, base + ".xlsx")
            result.to_excel(path, index=False)
        elif isinstance(result, dict):
            path = os.path.join(self.output_dir, base + ".json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(_jsonable(result), f, ensure_ascii=False, indent=2)
        else:
            raise ValueError("不支持保存该类型的结果")
        entry = HistoryEntry(now, operation_type, os.path.abspath(path), source_file)
        self.entries.append(entry)
        self._save_index()
        return entry

    def load_result(self, index: int):
        """Load a historical result (0-based index): DataFrame for xlsx, dict for json."""
        if not 0 <= index < len(self.entries):
            raise ValueError("历史记录编号无效")
        path = self.entries[index].result_file_path
        if not os.path.isfile(path):
            raise ValueError("历史结果文件不存在")
        if path.lower().endswith(".xlsx"):
            return pd.read_excel(path)
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

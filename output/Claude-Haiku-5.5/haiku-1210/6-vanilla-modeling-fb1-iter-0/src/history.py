"""Operation history: recording, saving results to files, persisting and loading history."""
import json
import os
import re
from dataclasses import asdict
from datetime import datetime

import pandas as pd

from models import HistoryEntry
from utils import ensure_output_dir


class OperationHistory:
    """Keeps the list of executed operations of the current session."""

    def __init__(self):
        self.entries = []

    def record(self, operation_type: str, parameters, summary: str,
               result_df: pd.DataFrame = None, saved_path: str = None) -> HistoryEntry:
        if result_df is not None and saved_path is None:
            saved_path = self.save_result(result_df, operation_type)
        entry = HistoryEntry(
            operation_type=operation_type,
            timestamp=datetime.now().isoformat(timespec="seconds"),
            parameters=str(parameters),
            summary=summary,
            saved_path=saved_path,
        )
        self.entries.append(entry)
        return entry

    def save_result(self, df: pd.DataFrame, operation_type: str) -> str:
        """Save a result table as CSV in the output directory and return its path."""
        out_dir = ensure_output_dir()
        safe_name = re.sub(r"[^\w]+", "_", operation_type).strip("_") or "result"
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(out_dir, f"result_{len(self.entries) + 1:03d}_{safe_name}_{stamp}.csv")
        df.to_csv(path, index=False, encoding="utf-8-sig")
        return path

    def display(self):
        if not self.entries:
            print("暂无历史记录。")
            return
        for index, entry in enumerate(self.entries, 1):
            print(f"{index}. [{entry.timestamp}] {entry.operation_type} | {entry.summary} | "
                  f"结果文件: {entry.saved_path or '无'}")

    def save(self, path: str) -> str:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump([asdict(entry) for entry in self.entries], handle, ensure_ascii=False, indent=2)
        return path

    def load(self, path: str) -> int:
        """Load history entries from a JSON file, replacing the current history."""
        with open(path, "r", encoding="utf-8") as handle:
            try:
                data = json.load(handle)
            except json.JSONDecodeError as exc:
                raise ValueError("历史记录文件格式不正确。") from exc
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式不正确。")
        entries = []
        for item in data:
            try:
                entries.append(HistoryEntry(**item))
            except TypeError as exc:
                raise ValueError("历史记录文件内容不完整。") from exc
        self.entries = entries
        return len(entries)

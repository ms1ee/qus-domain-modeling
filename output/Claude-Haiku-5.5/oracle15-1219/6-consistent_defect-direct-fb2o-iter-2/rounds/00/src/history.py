"""Operation history: records, persistent storage, loading and display of results."""

from __future__ import annotations

import datetime
import json
import os

import pandas as pd

DEFAULT_STORAGE_DIR = "history_store"


class HistoryManager:
    """Keeps an index of operations and stores result tables as CSV files."""

    def __init__(self, storage_dir: str = DEFAULT_STORAGE_DIR):
        self.storage_dir = storage_dir
        self.results_dir = os.path.join(storage_dir, "results")
        self.index_path = os.path.join(storage_dir, "index.json")
        os.makedirs(self.results_dir, exist_ok=True)
        self.entries = self._load_index()

    def _load_index(self) -> list:
        if not os.path.exists(self.index_path):
            return []
        try:
            with open(self.index_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def _save_index(self) -> None:
        with open(self.index_path, "w", encoding="utf-8") as handle:
            json.dump(self.entries, handle, ensure_ascii=False, indent=2)

    def _next_id(self) -> int:
        return max((int(e["id"]) for e in self.entries), default=0) + 1

    def record(self, operation: str, summary: str, df: pd.DataFrame | None = None) -> int:
        """Record an operation, optionally storing its result table. Returns the record id."""
        entry_id = self._next_id()
        file_name = None
        if df is not None:
            file_name = f"result_{entry_id}.csv"
            df.to_csv(os.path.join(self.results_dir, file_name), index=False, encoding="utf-8-sig")
        self.entries.append({
            "id": entry_id,
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "file": file_name,
        })
        self._save_index()
        return entry_id

    def list_entries(self) -> pd.DataFrame:
        """All history records as a table."""
        if not self.entries:
            return pd.DataFrame(columns=["id", "time", "operation", "summary", "has_result"])
        rows = [{
            "id": e["id"],
            "time": e["time"],
            "operation": e["operation"],
            "summary": e["summary"],
            "has_result": "是" if e.get("file") else "否",
        } for e in self.entries]
        return pd.DataFrame(rows)

    def get_entry(self, entry_id: int) -> dict:
        for entry in self.entries:
            if int(entry["id"]) == int(entry_id):
                return entry
        raise KeyError(f"不存在编号为 {entry_id} 的历史记录")

    def load_result(self, entry_id: int) -> pd.DataFrame:
        """Load the stored result table of a history record."""
        entry = self.get_entry(entry_id)
        if not entry.get("file"):
            raise ValueError(f"编号 {entry_id} 的记录没有保存结果数据")
        path = os.path.join(self.results_dir, entry["file"])
        if not os.path.exists(path):
            raise ValueError(f"结果文件缺失：{path}")
        return pd.read_csv(path, encoding="utf-8-sig")

    def export_result(self, entry_id: int, path: str) -> str:
        """Export a stored result to .xlsx or .csv depending on the file extension."""
        df = self.load_result(entry_id)
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        if path.lower().endswith(".xlsx"):
            df.to_excel(path, index=False, engine="openpyxl")
        else:
            df.to_csv(path, index=False, encoding="utf-8-sig")
        return path

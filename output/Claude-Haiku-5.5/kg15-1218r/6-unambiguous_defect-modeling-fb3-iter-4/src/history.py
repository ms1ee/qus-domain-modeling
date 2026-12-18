"""Operation history: records operations, saves/loads their results."""
import json
import os
from datetime import datetime

import pandas as pd

from models import HistoryEntry


class OperationHistory:
    """Keeps a JSON index of operations and CSV snapshots of their results."""

    INDEX_FILE = "history_index.json"

    def __init__(self, history_dir: str = "history"):
        self.history_dir = os.path.abspath(history_dir)
        self.entries: list = []
        self._load()

    @property
    def index_path(self) -> str:
        return os.path.join(self.history_dir, self.INDEX_FILE)

    def _load(self) -> None:
        if not os.path.isfile(self.index_path):
            return
        try:
            with open(self.index_path, "r", encoding="utf-8") as f:
                records = json.load(f)
            entries = []
            for r in records:
                entries.append(HistoryEntry(
                    operation_type=r["operation_type"],
                    timestamp=datetime.fromisoformat(r["timestamp"]),
                    summary=r.get("summary", ""),
                    saved_result_path=r.get("saved_result_path"),
                ))
            self.entries = entries
        except (OSError, ValueError, KeyError, TypeError):
            self.entries = []

    def _save_index(self) -> None:
        os.makedirs(self.history_dir, exist_ok=True)
        records = [{
            "operation_type": e.operation_type,
            "timestamp": e.timestamp.isoformat(timespec="seconds"),
            "summary": e.summary,
            "saved_result_path": e.saved_result_path,
        } for e in self.entries]
        with open(self.index_path, "w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=2)

    def add(self, operation_type: str, summary: str, result: pd.DataFrame | None = None) -> HistoryEntry:
        """Record an operation; if result is given it is saved as a CSV snapshot."""
        timestamp = datetime.now()
        saved_path = None
        if result is not None:
            os.makedirs(self.history_dir, exist_ok=True)
            name = f"result_{timestamp:%Y%m%d_%H%M%S_%f}_{len(self.entries) + 1}.csv"
            saved_path = os.path.join(self.history_dir, name)
            result.to_csv(saved_path, index=False, encoding="utf-8-sig")
        entry = HistoryEntry(operation_type=operation_type, timestamp=timestamp,
                             summary=summary, saved_result_path=saved_path)
        self.entries.append(entry)
        self._save_index()
        return entry

    def load_result(self, index: int) -> pd.DataFrame:
        """Load the saved result DataFrame of the entry at index (0-based)."""
        entry = self.entries[index]
        if not entry.saved_result_path or not os.path.isfile(entry.saved_result_path):
            raise ValueError("该历史记录没有可用的结果数据。")
        return pd.read_csv(entry.saved_result_path, encoding="utf-8-sig")

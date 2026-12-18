"""Operation history recording, result saving and loading."""
import json
import os
import uuid
from dataclasses import asdict
from datetime import datetime

import pandas as pd

from models import HistoryEntry


class HistoryManager:
    INDEX_FILE = "history.json"
    RESULT_DIR = "results"

    def __init__(self, base_dir: str):
        self.base_dir = os.path.abspath(base_dir)
        self.result_dir = os.path.join(self.base_dir, self.RESULT_DIR)
        self.index_path = os.path.join(self.base_dir, self.INDEX_FILE)
        os.makedirs(self.result_dir, exist_ok=True)
        self.entries = self._load_index()

    def _load_index(self) -> list:
        if not os.path.isfile(self.index_path):
            return []
        try:
            with open(self.index_path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            return [HistoryEntry(**item) for item in raw]
        except (OSError, ValueError, TypeError):
            return []

    def _save_index(self) -> None:
        with open(self.index_path, "w", encoding="utf-8") as fh:
            json.dump([asdict(e) for e in self.entries], fh, ensure_ascii=False, indent=2)

    def record(self, operation_type: str, description: str, df: pd.DataFrame = None) -> HistoryEntry:
        """Record an operation. If df is given, the result is saved to disk as well."""
        entry_id = uuid.uuid4().hex[:8]
        timestamp = datetime.now().isoformat(timespec="seconds")
        result_file = None
        if df is not None:
            result_file = os.path.join(self.result_dir, f"{entry_id}.csv")
            df.to_csv(result_file, index=False, encoding="utf-8-sig")
        entry = HistoryEntry(
            entryId=entry_id,
            operationType=operation_type,
            timestamp=timestamp,
            description=description,
            resultFile=result_file,
        )
        self.entries.append(entry)
        self._save_index()
        return entry

    def find(self, entry_id: str) -> HistoryEntry:
        for entry in self.entries:
            if entry.entryId == entry_id:
                return entry
        raise ValueError(f"未找到编号为“{entry_id}”的历史记录。")

    def load_result(self, entry_id: str) -> pd.DataFrame:
        entry = self.find(entry_id)
        if not entry.resultFile or not os.path.isfile(entry.resultFile):
            raise ValueError("该历史记录没有可用的结果文件。")
        return pd.read_csv(entry.resultFile, encoding="utf-8-sig")

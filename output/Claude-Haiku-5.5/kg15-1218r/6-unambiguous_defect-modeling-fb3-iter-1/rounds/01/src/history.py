"""Operation history: recording, saving results, loading results and exporting the log."""
import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime

import pandas as pd


@dataclass
class HistoryEntry:
    index: int
    operationName: str
    timestamp: str
    resultSummary: str
    resultFile: str = ""


class OperationHistory:
    def __init__(self, base_dir: str):
        self.base_dir = os.path.abspath(base_dir)
        self.results_dir = os.path.join(self.base_dir, "results")
        self.index_path = os.path.join(self.base_dir, "history_index.json")
        self.entries = []
        self._load_index()

    def _load_index(self) -> None:
        if not os.path.isfile(self.index_path):
            return
        try:
            with open(self.index_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            self.entries = [
                HistoryEntry(
                    index=int(item.get("index", i + 1)),
                    operationName=str(item.get("operationName", "")),
                    timestamp=str(item.get("timestamp", "")),
                    resultSummary=str(item.get("resultSummary", "")),
                    resultFile=str(item.get("resultFile", "")),
                )
                for i, item in enumerate(raw)
            ]
        except (OSError, ValueError, TypeError, AttributeError):
            self.entries = []

    def _save_index(self) -> None:
        os.makedirs(self.base_dir, exist_ok=True)
        with open(self.index_path, "w", encoding="utf-8") as f:
            json.dump([asdict(e) for e in self.entries], f, ensure_ascii=False, indent=2)

    def record(self, operation_name: str, summary: str, df: pd.DataFrame = None) -> HistoryEntry:
        """Record an operation; if df is given, its result is saved as CSV for later loading."""
        os.makedirs(self.results_dir, exist_ok=True)
        index = len(self.entries) + 1
        result_file = ""
        if df is not None:
            result_file = os.path.join(self.results_dir, f"result_{index:04d}.csv")
            df.to_csv(result_file, index=False, encoding="utf-8-sig")
        entry = HistoryEntry(
            index=index,
            operationName=operation_name,
            timestamp=datetime.now().isoformat(timespec="seconds"),
            resultSummary=summary,
            resultFile=result_file,
        )
        self.entries.append(entry)
        self._save_index()
        return entry

    def get(self, index: int) -> HistoryEntry:
        for entry in self.entries:
            if entry.index == index:
                return entry
        raise ValueError(f"历史记录编号 {index} 不存在。")

    def load_result(self, index: int) -> pd.DataFrame:
        entry = self.get(index)
        if not entry.resultFile or not os.path.isfile(entry.resultFile):
            raise ValueError("该历史记录没有可加载的结果数据。")
        return pd.read_csv(entry.resultFile, encoding="utf-8-sig")

    def export_log(self, file_path: str) -> str:
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump([asdict(e) for e in self.entries], f, ensure_ascii=False, indent=2)
        return os.path.abspath(file_path)

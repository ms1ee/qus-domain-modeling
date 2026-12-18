"""Operation history: JSON index of operations plus saved result files."""

import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import List

import pandas as pd

HISTORY_INDEX_NAME = "history.json"
RESULTS_DIR_NAME = "results"


@dataclass
class HistoryRecord:
    timestamp: str
    operationType: str
    resultPath: str


class OperationHistory:
    def __init__(self, base_dir: str = "output") -> None:
        self.name = "操作历史"
        self.base_dir = base_dir
        self.results_dir = os.path.join(base_dir, RESULTS_DIR_NAME)
        self.index_path = os.path.join(base_dir, HISTORY_INDEX_NAME)
        self.records: List[HistoryRecord] = self._load_index()

    def _load_index(self) -> List[HistoryRecord]:
        if not os.path.isfile(self.index_path):
            return []
        try:
            with open(self.index_path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            return [HistoryRecord(**item) for item in raw]
        except (json.JSONDecodeError, TypeError, OSError):
            return []

    def _save_index(self) -> None:
        os.makedirs(self.base_dir, exist_ok=True)
        with open(self.index_path, "w", encoding="utf-8") as fh:
            json.dump([asdict(r) for r in self.records], fh, ensure_ascii=False, indent=2)

    def add_operation(self, operation_type: str, result_path: str = "") -> HistoryRecord:
        record = HistoryRecord(datetime.now().isoformat(timespec="seconds"), operation_type, result_path)
        self.records.append(record)
        self._save_index()
        return record

    def save_result(self, df: pd.DataFrame, operation_type: str) -> str:
        """Persist a result table as CSV and log it in the history."""
        os.makedirs(self.results_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        safe_op = re.sub(r'[\\/:*?"<>|\s]+', "_", operation_type) or "result"
        path = os.path.abspath(os.path.join(self.results_dir, f"{stamp}_{safe_op}.csv"))
        df.to_csv(path, index=False, encoding="utf-8-sig")
        self.add_operation(operation_type, path)
        return path

    def list_records(self) -> List[HistoryRecord]:
        return list(self.records)

    def load_result(self, index: int) -> pd.DataFrame:
        if not 0 <= index < len(self.records):
            raise ValueError("历史记录序号无效。")
        record = self.records[index]
        if not record.resultPath:
            raise ValueError("该操作没有保存结果文件。")
        if not os.path.isfile(record.resultPath):
            raise FileNotFoundError(f"结果文件不存在: {record.resultPath}")
        return pd.read_csv(record.resultPath, encoding="utf-8-sig")

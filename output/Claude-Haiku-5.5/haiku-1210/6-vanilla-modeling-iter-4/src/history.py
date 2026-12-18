"""Operation history records with result saving, loading and display support."""
from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import List, Optional

import pandas as pd

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass
class HistoryRecord:
    operation_name: str
    timestamp: str
    result_path: Optional[str] = None


class OperationHistory:
    def __init__(self, base_dir: str) -> None:
        self.base_dir = base_dir
        self.results_dir = os.path.join(base_dir, "results")
        self.records: List[HistoryRecord] = []
        self.saved_at: Optional[str] = None

    def add(self, operation_name: str, result_df: Optional[pd.DataFrame] = None) -> HistoryRecord:
        result_path = self.save_result(result_df, operation_name) if result_df is not None else None
        record = HistoryRecord(operation_name, datetime.now().strftime(TIME_FORMAT), result_path)
        self.records.append(record)
        return record

    def save_result(self, df: pd.DataFrame, name: str) -> str:
        os.makedirs(self.results_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        safe = re.sub(r'[\\/:*?"<>|\s]+', "_", name).strip("_")[:40] or "result"
        path = os.path.join(self.results_dir, f"{stamp}_{safe}.csv")
        df.to_csv(path, index=False, encoding="utf-8-sig")
        return os.path.abspath(path)

    def load_result(self, path: Optional[str]) -> pd.DataFrame:
        if not path or not os.path.isfile(path):
            raise ValueError("该历史记录没有可用的结果文件。")
        try:
            return pd.read_csv(path, encoding="utf-8-sig")
        except Exception as exc:
            raise ValueError(f"读取结果文件失败: {exc}") from exc

    def save_to_file(self, file_path: Optional[str] = None) -> str:
        path = os.path.abspath(file_path or os.path.join(self.base_dir, "history.json"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.saved_at = datetime.now().strftime(TIME_FORMAT)
        payload = {"savedAt": self.saved_at, "records": [asdict(r) for r in self.records]}
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        return path

    def load_from_file(self, file_path: str) -> int:
        if not os.path.isfile(file_path):
            raise ValueError(f"历史文件不存在: {file_path}")
        try:
            with open(file_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"无法读取历史文件: {exc}") from exc
        try:
            records = [
                HistoryRecord(
                    operation_name=str(item["operation_name"]),
                    timestamp=str(item["timestamp"]),
                    result_path=item.get("result_path"),
                )
                for item in data["records"]
            ]
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError("历史文件格式不正确。") from exc
        self.records = records
        self.saved_at = data.get("savedAt")
        return len(records)

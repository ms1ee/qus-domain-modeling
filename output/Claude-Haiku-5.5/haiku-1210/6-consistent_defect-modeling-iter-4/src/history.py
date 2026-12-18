"""操作历史记录：记录、查看、保存与加载。"""
from __future__ import annotations

import json
import os
import re
from dataclasses import asdict
from datetime import datetime

import pandas as pd

from src.models import HistoryRecord
from src.utils import now_text


class OperationHistory:
    """记录每次操作；结果数据以 CSV 形式保存，便于之后加载查看。"""

    def __init__(self, results_dir: str = "results") -> None:
        self.results_dir = results_dir
        self.records: list[HistoryRecord] = []

    def __len__(self) -> int:
        return len(self.records)

    def add(self, operation_type: str, description: str = "",
            result: pd.DataFrame | None = None) -> HistoryRecord:
        result_path = ""
        if result is not None:
            os.makedirs(self.results_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            safe = re.sub(r"[^\w]+", "_", operation_type).strip("_") or "operation"
            result_path = os.path.abspath(
                os.path.join(self.results_dir, f"{stamp}_{len(self.records) + 1}_{safe}.csv")
            )
            result.to_csv(result_path, index=False, encoding="utf-8-sig")
        record = HistoryRecord(
            timestamp=now_text(),
            operation_type=operation_type,
            result_path=result_path,
            description=description,
        )
        self.records.append(record)
        return record

    def get(self, number: int) -> HistoryRecord:
        if not 1 <= number <= len(self.records):
            raise ValueError("历史记录编号超出范围。")
        return self.records[number - 1]

    def load_result(self, number: int) -> pd.DataFrame:
        record = self.get(number)
        if not record.result_path:
            raise ValueError("该历史记录没有保存结果数据。")
        if not os.path.isfile(record.result_path):
            raise FileNotFoundError(f"结果文件不存在：{record.result_path}")
        return pd.read_csv(record.result_path, encoding="utf-8-sig")

    def to_table(self) -> pd.DataFrame:
        rows = [
            {
                "编号": i,
                "时间": r.timestamp,
                "操作类型": r.operation_type,
                "说明": r.description,
                "结果文件": r.result_path,
            }
            for i, r in enumerate(self.records, 1)
        ]
        return pd.DataFrame(rows, columns=["编号", "时间", "操作类型", "说明", "结果文件"])

    def save(self, path: str) -> None:
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        payload = {"version": 1, "records": [asdict(r) for r in self.records]}
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)

    def load(self, path: str) -> int:
        with open(path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
        items = payload.get("records") if isinstance(payload, dict) else payload
        if not isinstance(items, list):
            raise ValueError("历史记录文件格式不正确。")
        count = 0
        for item in items:
            if not isinstance(item, dict) or "operation_type" not in item:
                raise ValueError("历史记录文件格式不正确。")
            self.records.append(HistoryRecord(
                timestamp=str(item.get("timestamp", "")),
                operation_type=str(item.get("operation_type", "")),
                result_path=str(item.get("result_path", "")),
                description=str(item.get("description", "")),
            ))
            count += 1
        return count

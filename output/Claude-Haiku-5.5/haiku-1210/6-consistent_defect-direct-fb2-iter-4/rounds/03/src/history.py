"""Operation history recording, persistence and display."""

from __future__ import annotations

import datetime
import io
import json
import os
from dataclasses import dataclass
from typing import List, Optional

import pandas as pd

HISTORY_VERSION = 1


@dataclass
class HistoryRecord:
    index: int
    timestamp: str
    operation: str
    summary: str
    data: Optional[pd.DataFrame] = None


class HistoryManager:
    """Keeps an ordered list of operation records and persists them as JSON."""

    def __init__(self) -> None:
        self._records: List[HistoryRecord] = []

    def __len__(self) -> int:
        return len(self._records)

    @property
    def records(self) -> List[HistoryRecord]:
        return list(self._records)

    def add(self, operation: str, summary: str, data: Optional[pd.DataFrame] = None) -> HistoryRecord:
        record = HistoryRecord(
            index=len(self._records) + 1,
            timestamp=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation=operation,
            summary=summary,
            data=data.copy() if data is not None else None,
        )
        self._records.append(record)
        return record

    def get(self, index: int) -> HistoryRecord:
        if not 1 <= index <= len(self._records):
            raise ValueError("历史记录编号不存在。")
        return self._records[index - 1]

    def clear(self) -> None:
        self._records = []

    def save(self, path: str) -> str:
        payload = {"version": HISTORY_VERSION, "records": []}
        for record in self._records:
            payload["records"].append(
                {
                    "timestamp": record.timestamp,
                    "operation": record.operation,
                    "summary": record.summary,
                    "data": None
                    if record.data is None
                    else record.data.to_json(orient="split", date_format="iso", force_ascii=False),
                }
            )
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            raise ValueError(f"保存历史文件失败: {exc}") from exc
        return path

    def load(self, path: str) -> int:
        """Load records from a JSON file and append them to the history."""
        if not os.path.isfile(path):
            raise ValueError(f"历史文件不存在: {path}")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError("历史文件格式错误，无法解析。") from exc
        records = payload.get("records") if isinstance(payload, dict) else None
        if not isinstance(records, list):
            raise ValueError("历史文件格式错误。")
        for item in records:
            if not isinstance(item, dict):
                raise ValueError("历史文件格式错误。")
            data = None
            if item.get("data"):
                data = pd.read_json(io.StringIO(item["data"]), orient="split")
            self._records.append(
                HistoryRecord(
                    index=len(self._records) + 1,
                    timestamp=str(item.get("timestamp", "")),
                    operation=str(item.get("operation", "")),
                    summary=str(item.get("summary", "")),
                    data=data,
                )
            )
        return len(records)

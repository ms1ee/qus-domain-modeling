"""Operation history management with saving and loading support."""

from __future__ import annotations

import datetime as dt
import json
import math
import numbers
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import pandas as pd

RESULT_FILE_PREFIX = "result_"
INDEX_FILE = "history.json"


@dataclass
class HistoryRecord:
    """A single operation record."""

    record_id: int
    timestamp: str
    operation: str
    summary: str
    data: Any = None


def to_jsonable(obj: Any) -> Any:
    """Convert nested Python / pandas / numpy objects into JSON-friendly structures."""
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_jsonable(v) for v in obj]
    if obj is None or isinstance(obj, (str, bool)):
        return obj
    if isinstance(obj, numbers.Integral):
        return int(obj)
    if isinstance(obj, numbers.Real):
        value = float(obj)
        return None if math.isnan(value) else value
    if isinstance(obj, (dt.datetime, dt.date)):
        return obj.isoformat()
    if isinstance(obj, pd.DataFrame):
        return obj.to_dict(orient="records")
    return str(obj)


class HistoryManager:
    """Keeps operation records in memory and persists them to a directory."""

    def __init__(self) -> None:
        self._records: List[HistoryRecord] = []
        self._next_id = 1

    def __len__(self) -> int:
        return len(self._records)

    def add(self, operation: str, summary: str, data: Any = None) -> HistoryRecord:
        record = HistoryRecord(
            record_id=self._next_id,
            timestamp=dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation=operation,
            summary=summary,
            data=data,
        )
        self._next_id += 1
        self._records.append(record)
        return record

    def records(self) -> List[HistoryRecord]:
        return list(self._records)

    def get(self, record_id: int) -> Optional[HistoryRecord]:
        for record in self._records:
            if record.record_id == record_id:
                return record
        return None

    def clear(self) -> None:
        self._records.clear()

    def save(self, directory: str) -> int:
        """Save all records (and their results) to ``directory``. Returns record count."""
        os.makedirs(directory, exist_ok=True)
        index: List[Dict[str, Any]] = []
        for record in self._records:
            entry: Dict[str, Any] = {
                "id": record.record_id,
                "timestamp": record.timestamp,
                "operation": record.operation,
                "summary": record.summary,
                "data_type": "none",
                "data_file": None,
            }
            if isinstance(record.data, pd.DataFrame):
                file_name = f"{RESULT_FILE_PREFIX}{record.record_id:03d}.csv"
                record.data.to_csv(os.path.join(directory, file_name), index=False, encoding="utf-8-sig")
                entry["data_type"] = "dataframe"
                entry["data_file"] = file_name
            elif isinstance(record.data, dict):
                file_name = f"{RESULT_FILE_PREFIX}{record.record_id:03d}.json"
                with open(os.path.join(directory, file_name), "w", encoding="utf-8") as fh:
                    json.dump(to_jsonable(record.data), fh, ensure_ascii=False, indent=2)
                entry["data_type"] = "dict"
                entry["data_file"] = file_name
            index.append(entry)

        with open(os.path.join(directory, INDEX_FILE), "w", encoding="utf-8") as fh:
            json.dump({"records": index}, fh, ensure_ascii=False, indent=2)
        return len(index)

    def load(self, directory: str) -> int:
        """Load records saved by :meth:`save`, appending them to the current history."""
        index_path = os.path.join(directory, INDEX_FILE)
        if not os.path.isfile(index_path):
            raise FileNotFoundError(f"目录中没有历史记录索引文件: {index_path}")
        with open(index_path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)

        loaded = 0
        for entry in payload.get("records", []):
            data: Any = None
            file_name = entry.get("data_file")
            if file_name:
                path = os.path.join(directory, file_name)
                if entry.get("data_type") == "dataframe" and os.path.isfile(path):
                    data = pd.read_csv(path, encoding="utf-8-sig")
                elif entry.get("data_type") == "dict" and os.path.isfile(path):
                    with open(path, "r", encoding="utf-8") as fh:
                        data = json.load(fh)
            record = self.add(entry.get("operation", ""), entry.get("summary", ""), data)
            record.timestamp = entry.get("timestamp", record.timestamp)
            loaded += 1
        return loaded

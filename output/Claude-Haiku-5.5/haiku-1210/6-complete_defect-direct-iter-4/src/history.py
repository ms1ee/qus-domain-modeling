"""Operation history management with JSON persistence and Excel export helpers."""
from __future__ import annotations

import json
import math
import os
from datetime import date, datetime
from typing import Any, List, Optional

import numpy as np
import pandas as pd


def _scalar(value: Any) -> Any:
    """Convert a value into a JSON-serializable scalar."""
    if value is None:
        return None
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, (bool, int, float, str)):
        return value
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, (datetime, date, pd.Timestamp)):
        return value.isoformat()
    return str(value)


def _jsonable_value(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _jsonable_value(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable_value(v) for v in obj]
    return _scalar(obj)


def to_jsonable(result: Any) -> Any:
    """Serialize a result (DataFrame, dict or scalar) into a JSON-friendly structure."""
    if result is None:
        return None
    if isinstance(result, pd.DataFrame):
        frame = result.astype(object).where(result.notna(), None)
        rows = [[_scalar(v) for v in row] for row in frame.values.tolist()]
        return {
            "type": "dataframe",
            "columns": [str(c) for c in result.columns],
            "data": rows,
        }
    return {"type": "dict", "data": _jsonable_value(result)}


def from_jsonable(data: Any) -> Any:
    """Rebuild a result from its serialized form."""
    if data is None:
        return None
    if isinstance(data, dict) and data.get("type") == "dataframe":
        return pd.DataFrame(data.get("data", []), columns=data.get("columns", []))
    if isinstance(data, dict) and data.get("type") == "dict":
        return data.get("data")
    return data


def _flatten(obj: Any, prefix: str, rows: list) -> None:
    if isinstance(obj, dict):
        if not obj:
            rows.append((prefix, ""))
            return
        for key, value in obj.items():
            name = str(key) if not prefix else f"{prefix}.{key}"
            _flatten(value, name, rows)
    else:
        if obj is None or isinstance(obj, (int, float, str, bool)):
            rows.append((prefix, obj))
        else:
            rows.append((prefix, str(obj)))


def result_to_dataframe(result: Any) -> Optional[pd.DataFrame]:
    """Convert a stored result into a DataFrame suitable for Excel export."""
    if result is None:
        return None
    if isinstance(result, pd.DataFrame):
        return result
    rows: list = []
    _flatten(result, "", rows)
    return pd.DataFrame(rows, columns=["项目", "值"])


class HistoryManager:
    """Keeps the operation history of the current session."""

    def __init__(self) -> None:
        self._records: List[dict] = []

    def __len__(self) -> int:
        return len(self._records)

    @property
    def records(self) -> List[dict]:
        return list(self._records)

    def add(self, operation: str, summary: str, result: Any = None) -> dict:
        record = {
            "序号": len(self._records) + 1,
            "时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": operation,
            "摘要": summary,
            "结果": result,
            "来源": "本次会话",
        }
        self._records.append(record)
        return record

    def get(self, index: int) -> dict:
        if not 1 <= index <= len(self._records):
            raise IndexError("历史记录序号不存在")
        return self._records[index - 1]

    def clear(self) -> None:
        self._records = []

    def save(self, path: str) -> int:
        """Save all records to a JSON file. Returns the number of saved records."""
        data = [
            {
                "序号": r["序号"],
                "时间": r["时间"],
                "操作": r["操作"],
                "摘要": r["摘要"],
                "结果": to_jsonable(r["结果"]),
            }
            for r in self._records
        ]
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        return len(data)

    def load(self, path: str) -> int:
        """Load records from a JSON file and append them to the history."""
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式不正确")
        source = f"文件:{os.path.basename(path)}"
        count = 0
        for item in data:
            if not isinstance(item, dict):
                continue
            self._records.append({
                "序号": len(self._records) + 1,
                "时间": item.get("时间", ""),
                "操作": item.get("操作", ""),
                "摘要": item.get("摘要", ""),
                "结果": from_jsonable(item.get("结果")),
                "来源": source,
            })
            count += 1
        return count

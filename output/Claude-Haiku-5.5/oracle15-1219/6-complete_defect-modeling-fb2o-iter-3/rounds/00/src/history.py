"""Operation history recording, viewing, saving and loading."""

import json
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Any, List

import pandas as pd

MAX_SNAPSHOT_ROWS = 10
MAX_SNAPSHOT_CHARS = 2000


@dataclass
class OperationHistoryEntry:
    timestamp: datetime
    operationType: str
    resultSnapshot: str
    result: Any = None  # in-memory result object (not persisted to JSON)


def make_snapshot(result) -> str:
    if isinstance(result, pd.DataFrame):
        text = (f"表格结果：{result.shape[0]} 行 × {result.shape[1]} 列\n"
                + result.head(MAX_SNAPSHOT_ROWS).to_string(index=False))
    elif isinstance(result, dict):
        lines = []
        for key, value in result.items():
            if isinstance(value, pd.DataFrame):
                lines.append(f"{key}: (表格 {value.shape[0]} 行)")
            else:
                lines.append(f"{key}: {value}")
        text = "\n".join(lines)
    else:
        text = str(result)
    return text[:MAX_SNAPSHOT_CHARS]


class OperationHistory:
    def __init__(self):
        self._entries: List[OperationHistoryEntry] = []

    def add(self, operation_type, result) -> OperationHistoryEntry:
        entry = OperationHistoryEntry(
            timestamp=datetime.now(),
            operationType=operation_type,
            resultSnapshot=make_snapshot(result),
            result=result,
        )
        self._entries.append(entry)
        return entry

    def entries(self):
        return list(self._entries)

    def __len__(self):
        return len(self._entries)

    def get(self, index) -> OperationHistoryEntry:
        if index < 0 or index >= len(self._entries):
            raise ValueError("历史记录编号不存在。")
        return self._entries[index]

    def save_json(self, file_path) -> int:
        payload = [
            {
                "timestamp": entry.timestamp.isoformat(timespec="seconds"),
                "operationType": entry.operationType,
                "resultSnapshot": entry.resultSnapshot,
            }
            for entry in self._entries
        ]
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        try:
            with open(file_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            raise ValueError(f"历史记录保存失败：{exc}") from exc
        return len(payload)

    def load_json(self, file_path) -> int:
        if not file_path or not os.path.isfile(file_path):
            raise ValueError("历史记录文件不存在。")
        try:
            with open(file_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (json.JSONDecodeError, OSError) as exc:
            raise ValueError(f"历史记录文件无法解析：{exc}") from exc
        if not isinstance(payload, list):
            raise ValueError("历史记录文件格式不正确。")
        count = 0
        for item in payload:
            try:
                timestamp = datetime.fromisoformat(item["timestamp"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError("历史记录文件中的时间格式不正确。") from exc
            self._entries.append(OperationHistoryEntry(
                timestamp=timestamp,
                operationType=str(item.get("operationType", "")),
                resultSnapshot=str(item.get("resultSnapshot", "")),
                result=None,
            ))
            count += 1
        return count

    def save_result(self, index, file_path) -> str:
        entry = self.get(index)
        if not isinstance(entry.result, pd.DataFrame):
            raise ValueError("该历史记录没有可保存的表格结果（可能是从文件加载的记录）。")
        if file_path.lower().endswith(".csv"):
            directory = os.path.dirname(os.path.abspath(file_path))
            os.makedirs(directory, exist_ok=True)
            entry.result.to_csv(file_path, index=False, encoding="utf-8-sig")
        else:
            if not file_path.lower().endswith(".xlsx"):
                file_path += ".xlsx"
            directory = os.path.dirname(os.path.abspath(file_path))
            os.makedirs(directory, exist_ok=True)
            entry.result.to_excel(file_path, index=False)
        return file_path

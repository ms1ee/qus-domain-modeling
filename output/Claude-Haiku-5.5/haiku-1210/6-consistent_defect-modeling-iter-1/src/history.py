"""Operation history recording, saving, and loading."""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass
class OperationRecord:
    timestamp: datetime
    operation_type: str
    result_data: str
    is_saved: bool = False
    worksheet: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp.isoformat(timespec="seconds"),
            "operation_type": self.operation_type,
            "result_data": self.result_data,
            "is_saved": self.is_saved,
            "worksheet": self.worksheet,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OperationRecord":
        try:
            return cls(
                timestamp=datetime.fromisoformat(str(data["timestamp"])),
                operation_type=str(data["operation_type"]),
                result_data=str(data.get("result_data", "")),
                is_saved=True,
                worksheet=data.get("worksheet"),
            )
        except (KeyError, ValueError, TypeError) as exc:
            raise ValueError("历史记录内容格式不正确。") from exc


def _write_json(path: str, payload: dict[str, Any]) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)


class OperationHistory:
    def __init__(self, history_id: str | None = None) -> None:
        self.history_id = history_id or uuid.uuid4().hex[:8]
        self._records: list[OperationRecord] = []

    @property
    def records(self) -> list[OperationRecord]:
        return list(self._records)

    def __len__(self) -> int:
        return len(self._records)

    def add(self, operation_type: str, result_data: str, worksheet: str | None = None) -> OperationRecord:
        record = OperationRecord(
            timestamp=datetime.now(),
            operation_type=operation_type,
            result_data=result_data,
            is_saved=False,
            worksheet=worksheet,
        )
        self._records.append(record)
        return record

    def get(self, number: int) -> OperationRecord:
        """Return the record with the 1-based display number."""
        if not 1 <= number <= len(self._records):
            raise IndexError(f"记录编号超出范围，应为 1 到 {len(self._records)}。")
        return self._records[number - 1]

    def save_record(self, number: int, path: str) -> str:
        record = self.get(number)
        _write_json(path, {"history_id": self.history_id, "records": [record.to_dict()]})
        record.is_saved = True
        return os.path.abspath(path)

    def save_all(self, path: str) -> str:
        _write_json(path, {"history_id": self.history_id,
                           "records": [record.to_dict() for record in self._records]})
        for record in self._records:
            record.is_saved = True
        return os.path.abspath(path)

    def load(self, path: str) -> int:
        """Load records from a JSON file and append them to the history. Returns the loaded count."""
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError("历史记录文件不是有效的 JSON 格式。") from exc
        items = payload.get("records") if isinstance(payload, dict) else payload
        if not isinstance(items, list):
            raise ValueError("历史记录文件格式不正确。")
        loaded = [OperationRecord.from_dict(item) for item in items]
        self._records.extend(loaded)
        return len(loaded)

"""Operation history: recording, viewing, saving and loading."""
from __future__ import annotations

import datetime as dt
import json
import os

from models import OperationRecord


class HistoryManager:
    def __init__(self) -> None:
        self._records: list[OperationRecord] = []

    @property
    def records(self) -> list[OperationRecord]:
        return list(self._records)

    def __len__(self) -> int:
        return len(self._records)

    def add(self, operation_type: str, content: str = "",
            saved_file_path: str | None = None) -> OperationRecord:
        record = OperationRecord(
            operation_type=operation_type,
            timestamp=dt.datetime.now(),
            content=content,
            saved_file_path=saved_file_path,
        )
        self._records.append(record)
        return record

    def get(self, index: int) -> OperationRecord:
        """index is 1-based."""
        if not 1 <= index <= len(self._records):
            raise ValueError(f"历史记录编号无效，应在 1 到 {len(self._records)} 之间。")
        return self._records[index - 1]

    def summary_text(self) -> str:
        if not self._records:
            return "暂无历史记录。"
        lines = []
        for i, rec in enumerate(self._records, 1):
            saved = f" [已保存: {rec.saved_file_path}]" if rec.saved_file_path else ""
            lines.append(f"{i}. [{rec.timestamp:%Y-%m-%d %H:%M:%S}] {rec.operation_type}{saved}")
        return "\n".join(lines)

    def save_record_content(self, index: int, path: str) -> str:
        record = self.get(index)
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(record.content)
        record.saved_file_path = os.path.abspath(path)
        return record.saved_file_path

    def save_to_file(self, path: str) -> str:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump([r.to_dict() for r in self._records], fh, ensure_ascii=False, indent=2)
        return os.path.abspath(path)

    def load_from_file(self, path: str, append: bool = False) -> int:
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史记录文件不存在：{path}")
        with open(path, "r", encoding="utf-8") as fh:
            try:
                data = json.load(fh)
            except json.JSONDecodeError as exc:
                raise ValueError("历史记录文件不是有效的JSON格式。") from exc
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式不正确。")
        loaded = [OperationRecord.from_dict(item) for item in data]
        if not append:
            self._records = []
        self._records.extend(loaded)
        return len(loaded)

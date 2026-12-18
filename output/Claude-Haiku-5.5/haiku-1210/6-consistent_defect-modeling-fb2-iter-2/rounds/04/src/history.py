"""Operation history: in-memory records with JSON save / load and text export."""
from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime

MAX_RESULT_LENGTH = 20000
DEFAULT_MAX_RECORDS = 50


@dataclass
class UserSession:
    sessionId: str
    startTime: datetime


@dataclass
class HistoryRecord:
    operationType: str
    timestamp: datetime
    resultData: str
    isSaved: bool = False

    def to_dict(self) -> dict:
        return {
            "operationType": self.operationType,
            "timestamp": self.timestamp.isoformat(timespec="seconds"),
            "resultData": self.resultData,
            "isSaved": self.isSaved,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "HistoryRecord":
        return cls(
            operationType=str(data.get("operationType", "未知操作")),
            timestamp=datetime.fromisoformat(data.get("timestamp", datetime.now().isoformat())),
            resultData=str(data.get("resultData", "")),
            isSaved=True,
        )


class OperationHistory:
    """Keeps at most max_records records; oldest unsaved records are removed first."""

    def __init__(self, max_records: int = DEFAULT_MAX_RECORDS, session: UserSession = None):
        if max_records < 1:
            raise ValueError("历史记录上限必须为正整数。")
        self.maxRecords = max_records
        self.session = session or UserSession(uuid.uuid4().hex[:8], datetime.now())
        self._records: list = []

    def __len__(self) -> int:
        return len(self._records)

    def records(self) -> list:
        return list(self._records)

    def add(self, operation_type: str, result_text: str, is_saved: bool = False) -> HistoryRecord:
        text = result_text
        if len(text) > MAX_RESULT_LENGTH:
            text = text[:MAX_RESULT_LENGTH] + "\n...(结果已截断)"
        record = HistoryRecord(operation_type, datetime.now(), text, is_saved)
        self._records.append(record)
        self._trim()
        return record

    def _trim(self) -> None:
        while len(self._records) > self.maxRecords:
            for index, record in enumerate(self._records):
                if not record.isSaved:
                    del self._records[index]
                    break
            else:
                del self._records[0]

    def get(self, index: int) -> HistoryRecord:
        """Get a record by 1-based index."""
        if not 1 <= index <= len(self._records):
            raise ValueError(f"记录编号必须在 1 到 {len(self._records)} 之间。")
        return self._records[index - 1]

    def show(self, limit: int = None) -> str:
        if not self._records:
            return "暂无历史记录。"
        lines = [f"会话编号：{self.session.sessionId}（开始于 {self.session.startTime:%Y-%m-%d %H:%M:%S}）"]
        records = self._records if limit is None else self._records[-limit:]
        offset = len(self._records) - len(records)
        for number, record in enumerate(records, start=offset + 1):
            flag = "已保存" if record.isSaved else "未保存"
            first_line = record.resultData.splitlines()[0] if record.resultData else ""
            lines.append(f"[{number}] {record.timestamp:%Y-%m-%d %H:%M:%S} {record.operationType} ({flag})")
            lines.append(f"     {first_line[:100]}")
        return "\n".join(lines)

    def mark_saved(self, index: int) -> None:
        self.get(index).isSaved = True

    def save_to_file(self, path: str) -> int:
        """Save all history records to a JSON file; returns the number of saved records."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        payload = {
            "sessionId": self.session.sessionId,
            "records": [record.to_dict() for record in self._records],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        for record in self._records:
            record.isSaved = True
        return len(self._records)

    def load_from_file(self, path: str) -> int:
        """Load records from a JSON file and append them to the history."""
        if not os.path.isfile(path):
            raise ValueError(f"历史文件不存在：{path}")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            items = payload["records"]
            loaded = [HistoryRecord.from_dict(item) for item in items]
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError(f"历史文件格式错误：{exc}") from exc
        self._records.extend(loaded)
        self._trim()
        return len(loaded)

    def export_record_text(self, index: int, path: str) -> str:
        record = self.get(index)
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8-sig") as handle:
            handle.write(record.resultData)
        return path

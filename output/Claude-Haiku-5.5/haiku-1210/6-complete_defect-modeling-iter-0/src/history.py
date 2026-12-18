"""Operation history recording, persistence (JSON) and display."""
import json
import os
import uuid
from datetime import datetime
from typing import List, Optional

from models import HistoryEntry


class OperationHistory:
    def __init__(self, session_id: Optional[str] = None) -> None:
        self.session_id = session_id or f"{datetime.now():%Y%m%d%H%M%S}-{uuid.uuid4().hex[:6]}"
        self.entries: List[HistoryEntry] = []

    def record(self, operation_type: str, result_path: Optional[str] = None) -> HistoryEntry:
        entry = HistoryEntry(timestamp=datetime.now(), operation_type=operation_type,
                             result_path=result_path)
        self.entries.append(entry)
        return entry

    def format_lines(self) -> List[str]:
        if not self.entries:
            return ["暂无操作历史记录。"]
        lines = [f"会话编号：{self.session_id}",
                 f"{'序号':<6}{'时间':<22}{'操作类型':<18}结果路径"]
        for index, entry in enumerate(self.entries, start=1):
            timestamp = f"{entry.timestamp:%Y-%m-%d %H:%M:%S}"
            lines.append(f"{index:<6}{timestamp:<22}{entry.operation_type:<18}"
                         f"{entry.result_path or '-'}")
        return lines

    def save(self, file_path: str) -> None:
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        payload = {
            "session_id": self.session_id,
            "entries": [
                {
                    "timestamp": entry.timestamp.isoformat(),
                    "operation_type": entry.operation_type,
                    "result_path": entry.result_path,
                }
                for entry in self.entries
            ],
        }
        with open(file_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, file_path: str) -> "OperationHistory":
        if not os.path.isfile(file_path):
            raise FileNotFoundError(f"历史记录文件不存在：{file_path}")
        try:
            with open(file_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            history = cls(session_id=payload.get("session_id"))
            for item in payload.get("entries", []):
                history.entries.append(HistoryEntry(
                    timestamp=datetime.fromisoformat(item["timestamp"]),
                    operation_type=item["operation_type"],
                    result_path=item.get("result_path"),
                ))
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"历史记录文件格式不正确：{exc}") from exc
        return history

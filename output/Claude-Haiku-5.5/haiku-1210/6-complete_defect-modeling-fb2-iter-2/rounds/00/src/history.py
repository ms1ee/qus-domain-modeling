"""操作历史记录模块：记录、展示、保存与加载历史结果。"""
from __future__ import annotations

import datetime as dt
import json
import os
from typing import Any, Dict, List, Optional

MAX_SNAPSHOT_LENGTH = 500


class HistoryEntry:
    """单条历史记录（HistoryEntry）。"""

    def __init__(
        self,
        operation_type: str,
        timestamp: Optional[str] = None,
        result_snapshot: str = "",
        loaded: bool = False,
    ) -> None:
        self.operation_type = operation_type
        self.timestamp = timestamp or dt.datetime.now().isoformat(timespec="seconds")
        self.result_snapshot = (result_snapshot or "")[:MAX_SNAPSHOT_LENGTH]
        self.loaded = loaded

    def to_dict(self) -> Dict[str, Any]:
        return {
            "operationType": self.operation_type,
            "timestamp": self.timestamp,
            "resultSnapshot": self.result_snapshot,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any], loaded: bool = True) -> "HistoryEntry":
        return cls(
            operation_type=str(data.get("operationType", "未知操作")),
            timestamp=data.get("timestamp"),
            result_snapshot=str(data.get("resultSnapshot", "")),
            loaded=loaded,
        )


class OperationHistory:
    """操作历史（OperationHistory）。"""

    def __init__(self) -> None:
        self.entries: List[HistoryEntry] = []
        self.saved_at: Optional[str] = None

    def record(self, operation_type: str, result_snapshot: str = "") -> HistoryEntry:
        entry = HistoryEntry(operation_type, result_snapshot=result_snapshot)
        self.entries.append(entry)
        return entry

    def display(self) -> str:
        if not self.entries:
            return "暂无历史记录。"
        lines = []
        for index, entry in enumerate(self.entries, 1):
            tag = " [已加载]" if entry.loaded else ""
            lines.append(f"{index}. [{entry.timestamp}] {entry.operation_type}{tag}")
            if entry.result_snapshot:
                lines.append(f"     结果: {entry.result_snapshot}")
        return "\n".join(lines)

    def save(self, path: str) -> str:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        self.saved_at = dt.datetime.now().isoformat(timespec="seconds")
        payload = {
            "savedAt": self.saved_at,
            "entries": [entry.to_dict() for entry in self.entries],
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        return os.path.abspath(path)

    def load(self, path: str) -> int:
        """加载历史文件并追加到当前历史，返回加载的条数。"""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史文件不存在: {path}")
        try:
            with open(path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError("历史文件不是有效的 JSON 格式") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("entries"), list):
            raise ValueError("历史文件格式不正确")
        loaded = [HistoryEntry.from_dict(item) for item in payload["entries"] if isinstance(item, dict)]
        self.entries.extend(loaded)
        return len(loaded)

    def clear(self) -> None:
        self.entries = []

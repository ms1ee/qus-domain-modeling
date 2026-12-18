"""操作历史记录：添加、保存（JSON）、加载与展示。"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class HistoryEntry:
    operation_type: str
    timestamp: str
    result_path: str = ""
    user_inputs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "operationType": self.operation_type,
            "timestamp": self.timestamp,
            "resultPath": self.result_path,
            "userInputs": list(self.user_inputs),
        }

    @classmethod
    def from_dict(cls, data) -> "HistoryEntry":
        if not isinstance(data, dict):
            raise ValueError("历史记录条目格式错误。")
        inputs = data.get("userInputs", [])
        if not isinstance(inputs, list):
            raise ValueError("历史记录条目的参数格式错误。")
        return cls(
            operation_type=str(data.get("operationType", "")),
            timestamp=str(data.get("timestamp", "")),
            result_path=str(data.get("resultPath", "")),
            user_inputs=[str(x) for x in inputs],
        )


class OperationHistory:
    def __init__(self, entries: list[HistoryEntry] | None = None) -> None:
        self.entries: list[HistoryEntry] = list(entries) if entries else []
        self.saved_at: str | None = None

    def add(self, operation_type: str, result_path: str = "",
            user_inputs: list | None = None) -> HistoryEntry:
        entry = HistoryEntry(
            operation_type=operation_type,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            result_path=result_path or "",
            user_inputs=[str(x) for x in (user_inputs or [])],
        )
        self.entries.append(entry)
        return entry

    def save(self, file_path: str) -> None:
        payload = {
            "savedAt": datetime.now().isoformat(timespec="seconds"),
            "entries": [e.to_dict() for e in self.entries],
        }
        with open(file_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, file_path: str) -> "OperationHistory":
        try:
            with open(file_path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError("历史记录文件格式错误，无法解析为 JSON。") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("entries"), list):
            raise ValueError("历史记录文件内容不符合要求。")
        history = cls([HistoryEntry.from_dict(item) for item in payload["entries"]])
        history.saved_at = payload.get("savedAt")
        return history

    def lines(self) -> list[str]:
        if not self.entries:
            return ["暂无操作历史。"]
        result = []
        for i, e in enumerate(self.entries, 1):
            line = f"{i}. [{e.timestamp}] {e.operation_type}"
            if e.result_path:
                line += f"  结果：{e.result_path}"
            if e.user_inputs:
                line += f"  参数：{'; '.join(e.user_inputs)}"
            result.append(line)
        return result

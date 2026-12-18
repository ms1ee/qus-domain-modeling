"""Operation history recording, saving and loading."""

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime


@dataclass
class OperationHistoryEntry:
    operation_type: str
    timestamp: str
    result_path: str
    status: str  # 'success' or 'failed'


class OperationHistory:
    """In-memory operation history with JSON persistence."""

    def __init__(self, entries=None):
        self._entries = list(entries or [])

    def add(self, operation_type, result_path="", status="success"):
        entry = OperationHistoryEntry(
            operation_type=str(operation_type),
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            result_path=str(result_path or ""),
            status=status,
        )
        self._entries.append(entry)
        return entry

    def entries(self):
        return list(self._entries)

    def __len__(self):
        return len(self._entries)

    def save(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump([asdict(entry) for entry in self._entries],
                      handle, ensure_ascii=False, indent=2)
        return path

    @classmethod
    def load(cls, path):
        if not path or not os.path.isfile(path):
            raise ValueError("历史文件不存在，请检查路径。")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"历史文件读取失败：{exc}") from exc
        if not isinstance(data, list):
            raise ValueError("历史文件格式不正确。")
        entries = []
        for item in data:
            if not isinstance(item, dict) or "operation_type" not in item or "timestamp" not in item:
                raise ValueError("历史文件记录格式不正确。")
            entries.append(OperationHistoryEntry(
                operation_type=str(item["operation_type"]),
                timestamp=str(item["timestamp"]),
                result_path=str(item.get("result_path", "")),
                status=str(item.get("status", "success")),
            ))
        return cls(entries)

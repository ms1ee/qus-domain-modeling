"""操作历史记录模块：记录、保存、加载与展示历史结果。"""
import json
import os
from datetime import datetime

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


class HistoryEntry:
    """对应领域模型 HistoryEntry。"""

    def __init__(self, operation_type, result_data, timestamp=None):
        self.timestamp = timestamp or datetime.now()
        self.operation_type = str(operation_type)
        self.result_data = str(result_data)

    def to_dict(self):
        return {
            "timestamp": self.timestamp.strftime(TIME_FORMAT),
            "operationType": self.operation_type,
            "resultData": self.result_data,
        }

    @classmethod
    def from_dict(cls, data):
        try:
            ts = datetime.strptime(data["timestamp"], TIME_FORMAT)
            return cls(data["operationType"], data["resultData"], ts)
        except (KeyError, ValueError, TypeError) as e:
            raise ValueError(f"历史记录格式无效: {e}")


class OperationHistory:
    """对应领域模型 OperationHistory。"""

    def __init__(self, created_at=None):
        self.created_at = created_at or datetime.now()
        self.entries = []

    def add(self, operation_type, result_data):
        entry = HistoryEntry(operation_type, result_data)
        self.entries.append(entry)
        return entry

    def clear(self):
        self.entries = []

    def save(self, file_path):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        payload = {
            "createdAt": self.created_at.strftime(TIME_FORMAT),
            "entries": [e.to_dict() for e in self.entries],
        }
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    def load(self, file_path):
        """从文件加载历史记录（替换当前记录），返回加载的条数。"""
        if not os.path.isfile(file_path):
            raise FileNotFoundError(f"历史记录文件不存在: {file_path}")
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                payload = json.load(f)
        except json.JSONDecodeError as e:
            raise ValueError(f"历史记录文件不是有效的 JSON: {e}")
        entries = [HistoryEntry.from_dict(d) for d in payload.get("entries", [])]
        self.entries = entries
        return len(entries)

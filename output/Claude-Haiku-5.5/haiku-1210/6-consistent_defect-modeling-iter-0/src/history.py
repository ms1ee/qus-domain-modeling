"""操作历史记录：记录、展示、保存与加载（JSON 格式）。"""

import datetime
import json
import os
import uuid
from dataclasses import asdict, dataclass

import pandas as pd


class HistoryError(ValueError):
    """历史记录读写失败。"""


@dataclass
class HistoryEntry:
    timestamp: str
    operationType: str
    resultData: str


def _to_text(result_data):
    if isinstance(result_data, pd.DataFrame):
        return result_data.head(20).to_string()
    return str(result_data)


class OperationHistory:
    """操作历史记录管理。"""

    def __init__(self):
        self.historyId = uuid.uuid4().hex
        self._entries = []

    @property
    def entries(self):
        return list(self._entries)

    def record(self, operation_type, result_data):
        entry = HistoryEntry(
            timestamp=datetime.datetime.now().isoformat(timespec="seconds"),
            operationType=str(operation_type),
            resultData=_to_text(result_data),
        )
        self._entries.append(entry)
        return entry

    def display(self, limit=None):
        if not self._entries:
            return "暂无历史记录。"
        items = self._entries if limit is None else self._entries[-limit:]
        lines = []
        for index, entry in enumerate(items, 1):
            lines.append(f"[{index}] {entry.timestamp}  {entry.operationType}")
            lines.append(entry.resultData)
            lines.append("-" * 40)
        return "\n".join(lines)

    def clear(self):
        self._entries.clear()

    def save(self, file_path):
        data = {
            "historyId": self.historyId,
            "entries": [asdict(entry) for entry in self._entries],
        }
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        try:
            with open(file_path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            raise HistoryError(f"保存历史记录失败：{exc}")
        return os.path.abspath(file_path)

    def load(self, file_path):
        """从 JSON 文件加载历史记录（追加到当前记录之后），返回加载条数。"""
        if not os.path.isfile(file_path):
            raise HistoryError(f"历史记录文件不存在：{file_path}")
        try:
            with open(file_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            raise HistoryError("历史记录文件无法读取或格式错误。")
        entries = data.get("entries") if isinstance(data, dict) else None
        if not isinstance(entries, list):
            raise HistoryError("历史记录文件格式错误：缺少 entries 列表。")
        loaded = []
        for item in entries:
            if not isinstance(item, dict) or not {"timestamp", "operationType", "resultData"} <= set(item):
                raise HistoryError("历史记录文件格式错误：条目字段不完整。")
            loaded.append(HistoryEntry(
                timestamp=str(item["timestamp"]),
                operationType=str(item["operationType"]),
                resultData=str(item["resultData"]),
            ))
        self._entries.extend(loaded)
        return len(loaded)

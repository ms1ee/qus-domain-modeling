"""操作历史管理：记录、展示、保存与加载历史记录及其结果。"""

import json
import os
from datetime import datetime

import pandas as pd

from models import HistoryEntry


class OperationHistory:
    """操作历史记录容器。"""

    def __init__(self):
        self._entries = []
        self._results = {}
        self.saved_path = None

    @property
    def entries(self):
        return list(self._entries)

    def __len__(self):
        return len(self._entries)

    def add(self, operation_type, result_summary, result=None) -> int:
        """添加一条历史记录，返回其索引（从 0 开始）。result 为可选的结果 DataFrame。"""
        entry = HistoryEntry(
            timestamp=datetime.now(),
            operation_type=operation_type,
            result_summary=result_summary,
        )
        self._entries.append(entry)
        index = len(self._entries) - 1
        if isinstance(result, pd.DataFrame):
            self._results[index] = result.copy()
        return index

    def format_lines(self):
        """返回用于展示的文本行列表。"""
        lines = []
        for i, entry in enumerate(self._entries, 1):
            stamp = entry.timestamp.strftime("%Y-%m-%d %H:%M:%S")
            has_result = "（含结果数据）" if (i - 1) in self._results else ""
            lines.append(f"{i}. [{stamp}] {entry.operation_type}: {entry.result_summary}{has_result}")
        return lines

    def get_entry(self, index):
        if index < 0 or index >= len(self._entries):
            raise ValueError("历史记录序号无效。")
        return self._entries[index]

    def get_result(self, index):
        self.get_entry(index)
        return self._results.get(index)

    def save(self, path) -> str:
        """将历史记录（操作类型、时间与摘要）保存为 JSON 文件。"""
        payload = {
            "saved_at": datetime.now().isoformat(timespec="seconds"),
            "entries": [
                {
                    "timestamp": e.timestamp.isoformat(timespec="seconds"),
                    "operation_type": e.operation_type,
                    "result_summary": e.result_summary,
                }
                for e in self._entries
            ],
        }
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        self.saved_path = path
        return path

    def load(self, path) -> int:
        """从 JSON 文件加载历史记录，返回加载的条数。结果数据不会被恢复。"""
        if not os.path.isfile(path):
            raise ValueError("历史记录文件不存在。")
        try:
            with open(path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
            raw_entries = payload["entries"]
            entries = []
            for item in raw_entries:
                entries.append(HistoryEntry(
                    timestamp=datetime.fromisoformat(item["timestamp"]),
                    operation_type=str(item["operation_type"]),
                    result_summary=str(item["result_summary"]),
                ))
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise ValueError("历史记录文件格式不正确。") from exc
        self._entries = entries
        self._results = {}
        self.saved_path = path
        return len(entries)

    def save_result(self, index, path, delimiter=",", encoding="utf-8") -> str:
        """将某条历史记录的结果数据保存为 CSV。"""
        result = self.get_result(index)
        if result is None:
            raise ValueError("该历史记录没有可保存的结果数据。")
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        result.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        return path

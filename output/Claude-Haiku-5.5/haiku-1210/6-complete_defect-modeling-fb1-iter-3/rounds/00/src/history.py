"""操作历史记录的存储、加载与展示。"""

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import List

TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass
class HistoryEntry:
    timestamp: str
    operation_type: str
    result_data: str


class OperationHistory:
    """操作历史：记录每次操作的类型与结果摘要，支持保存、加载与展示。"""

    def __init__(self) -> None:
        self.created_at = datetime.now()
        self._entries: List[HistoryEntry] = []

    @property
    def entries(self) -> List[HistoryEntry]:
        return list(self._entries)

    def __len__(self) -> int:
        return len(self._entries)

    def add(self, operation_type: str, result_data: str) -> HistoryEntry:
        entry = HistoryEntry(
            timestamp=datetime.now().strftime(TIMESTAMP_FORMAT),
            operation_type=str(operation_type),
            result_data=str(result_data),
        )
        self._entries.append(entry)
        return entry

    def get(self, index: int) -> HistoryEntry:
        """按 1 开始的编号获取记录。"""
        if index < 1 or index > len(self._entries):
            raise IndexError("记录编号超出范围。")
        return self._entries[index - 1]

    def format_summary(self) -> str:
        if not self._entries:
            return "暂无操作历史记录。"
        lines = []
        for i, entry in enumerate(self._entries, 1):
            preview = entry.result_data.replace("\n", " | ")
            if len(preview) > 80:
                preview = preview[:80] + "..."
            lines.append(f"{i}. [{entry.timestamp}] {entry.operation_type}：{preview}")
        return "\n".join(lines)

    def format_detail(self, index: int) -> str:
        entry = self.get(index)
        return (f"记录编号：{index}\n时间：{entry.timestamp}\n"
                f"操作类型：{entry.operation_type}\n结果：\n{entry.result_data}")

    def save(self, path: str) -> int:
        """保存全部历史记录为 JSON 文件，返回保存的记录数。"""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        payload = {
            "created_at": self.created_at.strftime(TIMESTAMP_FORMAT),
            "entries": [asdict(e) for e in self._entries],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return len(self._entries)

    def load(self, path: str) -> int:
        """从 JSON 文件加载历史记录（追加到当前记录之后），返回加载的记录数。"""
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"无法读取历史记录文件：{exc}") from exc
        entries = payload.get("entries") if isinstance(payload, dict) else payload
        if not isinstance(entries, list):
            raise ValueError("历史记录文件格式不正确。")
        required = ("timestamp", "operation_type", "result_data")
        loaded: List[HistoryEntry] = []
        for item in entries:
            if not isinstance(item, dict) or not all(k in item for k in required):
                raise ValueError("历史记录文件格式不正确。")
            loaded.append(HistoryEntry(
                timestamp=str(item["timestamp"]),
                operation_type=str(item["operation_type"]),
                result_data=str(item["result_data"]),
            ))
        self._entries.extend(loaded)
        return len(loaded)

    def save_entry_text(self, index: int, path: str) -> str:
        """将某条记录的完整结果保存为文本文件。"""
        content = self.format_detail(index)
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def clear(self) -> None:
        self._entries.clear()

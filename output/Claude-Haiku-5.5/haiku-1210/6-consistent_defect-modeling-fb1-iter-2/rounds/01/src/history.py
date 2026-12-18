"""操作历史记录：记录、展示、保存与加载历史结果。"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

import pandas as pd

SNAPSHOT_MAX_CHARS = 2000


@dataclass
class HistoryEntry:
    timestamp: str
    operation_type: str
    result_snapshot: str


def build_snapshot(content: Any) -> str:
    """将操作结果转换为可保存的文本快照。"""
    if isinstance(content, pd.DataFrame):
        text = content.head(10).to_string(index=False)
    elif isinstance(content, (dict, list)):
        text = json.dumps(content, ensure_ascii=False, indent=2, default=str)
    else:
        text = str(content)
    if len(text) > SNAPSHOT_MAX_CHARS:
        text = text[:SNAPSHOT_MAX_CHARS] + "\n...(结果已截断)"
    return text


class OperationHistory:
    """操作历史：记录操作类型与结果快照，支持保存、加载与查看。"""

    def __init__(self) -> None:
        self.created_at = datetime.now().isoformat(timespec="seconds")
        self.entries: list[HistoryEntry] = []

    def __len__(self) -> int:
        return len(self.entries)

    def record(self, operation_type: str, content: Any) -> HistoryEntry:
        entry = HistoryEntry(
            timestamp=datetime.now().isoformat(timespec="seconds"),
            operation_type=operation_type,
            result_snapshot=build_snapshot(content),
        )
        self.entries.append(entry)
        return entry

    def get(self, index: int) -> HistoryEntry:
        if not 0 <= index < len(self.entries):
            raise IndexError("历史记录编号超出范围。")
        return self.entries[index]

    def save(self, file_path: str) -> int:
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        payload = {
            "created_at": self.created_at,
            "entries": [asdict(entry) for entry in self.entries],
        }
        with open(file_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return len(self.entries)

    def load(self, file_path: str) -> int:
        """加载历史文件，加载的记录追加到当前历史末尾，返回加载条数。"""
        if not os.path.isfile(file_path):
            raise FileNotFoundError(f"历史记录文件不存在：{file_path}")
        try:
            with open(file_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError("历史记录文件格式错误（不是有效的 JSON）。") from exc
        raw_entries = payload.get("entries") if isinstance(payload, dict) else None
        if not isinstance(raw_entries, list):
            raise ValueError("历史记录文件缺少 entries 列表。")
        loaded: list[HistoryEntry] = []
        for item in raw_entries:
            try:
                loaded.append(HistoryEntry(
                    timestamp=str(item["timestamp"]),
                    operation_type=str(item["operation_type"]),
                    result_snapshot=str(item["result_snapshot"]),
                ))
            except (KeyError, TypeError) as exc:
                raise ValueError("历史记录条目格式错误。") from exc
        self.entries.extend(loaded)
        return len(loaded)

"""Operation history recording, viewing, saving and loading."""

import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

import pandas as pd


@dataclass
class HistoryEntry:
    timestamp: datetime
    operation_type: str
    summary: str = ""
    result_path: Optional[str] = None
    saved: bool = False
    result: Optional[pd.DataFrame] = field(default=None, repr=False)


class OperationHistory:
    """Keeps at most `max_entries` operation results; the oldest entries are dropped first."""

    def __init__(self, max_entries: int = 50):
        if max_entries < 1:
            raise ValueError("历史记录上限必须为正整数。")
        self.max_entries = max_entries
        self._entries: List[HistoryEntry] = []

    def __len__(self) -> int:
        return len(self._entries)

    def add(self, operation_type: str, result: Optional[pd.DataFrame] = None, summary: str = "") -> HistoryEntry:
        entry = HistoryEntry(
            timestamp=datetime.now(),
            operation_type=operation_type,
            summary=summary,
            result_path=None,
            saved=False,
            result=result.copy() if result is not None else None,
        )
        self._entries.append(entry)
        while len(self._entries) > self.max_entries:
            self._entries.pop(0)
        return entry

    def entries(self) -> List[HistoryEntry]:
        return list(self._entries)

    def get(self, index: int) -> HistoryEntry:
        """Get an entry by 1-based index."""
        if index < 1 or index > len(self._entries):
            raise ValueError(f"历史记录编号无效，有效范围为 1 至 {len(self._entries)}。")
        return self._entries[index - 1]

    def save(self, index: int, directory: str) -> str:
        """Save the result of entry `index` to `directory` (CSV for tables, TXT for summaries)."""
        entry = self.get(index)
        os.makedirs(directory, exist_ok=True)
        stamp = entry.timestamp.strftime("%Y%m%d_%H%M%S")
        safe_type = re.sub(r'[\\/:*?"<>|\s]', "_", entry.operation_type)
        base = f"{stamp}_{index}_{safe_type}"
        if entry.result is not None:
            path = os.path.join(directory, base + ".csv")
            entry.result.to_csv(path, index=False, encoding="utf-8-sig")
        else:
            path = os.path.join(directory, base + ".txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(entry.summary or entry.operation_type)
        entry.result_path = path
        entry.saved = True
        return path

    def load(self, file_path: str) -> HistoryEntry:
        """Load a previously saved CSV result into the history."""
        if not os.path.isfile(file_path):
            raise ValueError("历史结果文件不存在。")
        try:
            df = pd.read_csv(file_path, encoding="utf-8-sig")
        except Exception as exc:
            raise ValueError(f"读取历史结果失败：{exc}") from exc
        entry = self.add("加载历史结果", df, summary=f"从 {file_path} 加载")
        entry.result_path = file_path
        entry.saved = True
        return entry

"""Operation history records, result saving/loading and session state."""
import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional


@dataclass
class Result:
    saved_path: Optional[str]
    result_type: str
    content: str


@dataclass
class HistoryEntry:
    timestamp: datetime
    operation_type: str
    result: Optional[Result] = None


class OperationHistory:
    def __init__(self, max_entries: int = 100):
        if max_entries < 1:
            raise ValueError("历史记录上限必须为正整数。")
        self.max_entries = max_entries
        self._entries: List[HistoryEntry] = []

    def __len__(self) -> int:
        return len(self._entries)

    def add(self, operation_type: str, result: Optional[Result] = None) -> HistoryEntry:
        entry = HistoryEntry(datetime.now(), operation_type, result)
        self._entries.append(entry)
        overflow = len(self._entries) - self.max_entries
        if overflow > 0:
            del self._entries[0:overflow]
        return entry

    def entries(self) -> List[HistoryEntry]:
        return list(self._entries)

    def get(self, number: int) -> HistoryEntry:
        """number 为从 1 开始的历史记录编号。"""
        if not 1 <= number <= len(self._entries):
            raise ValueError(f"历史记录编号超出范围（1-{len(self._entries)}）。")
        return self._entries[number - 1]

    def format_list(self) -> str:
        if not self._entries:
            return "暂无操作历史记录。"
        lines = ["序号   时间                  操作类型"]
        for idx, entry in enumerate(self._entries, 1):
            mark = "（含结果）" if entry.result is not None else ""
            lines.append(f"{idx:<6} {entry.timestamp:%Y-%m-%d %H:%M:%S}   {entry.operation_type} {mark}")
        return "\n".join(lines)

    def save_result(self, number: int, output_dir: str) -> str:
        entry = self.get(number)
        if entry.result is None:
            raise ValueError("该历史记录没有可保存的结果。")
        os.makedirs(output_dir, exist_ok=True)
        filename = f"结果_{number}_{entry.timestamp:%Y%m%d%H%M%S}.txt"
        path = os.path.join(output_dir, filename)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(entry.result.content)
        entry.result.saved_path = os.path.abspath(path)
        return entry.result.saved_path

    def load_result_file(self, path: str) -> Result:
        if not os.path.isfile(path):
            raise FileNotFoundError(f"结果文件不存在：{path}")
        with open(path, "r", encoding="utf-8-sig") as handle:
            content = handle.read()
        result = Result(saved_path=os.path.abspath(path), result_type="text", content=content)
        self.add(f"加载结果文件：{os.path.basename(path)}", result)
        return result

    def export_history(self, path: str) -> str:
        records = [
            {
                "时间": entry.timestamp.isoformat(timespec="seconds"),
                "操作类型": entry.operation_type,
                "是否含结果": entry.result is not None,
            }
            for entry in self._entries
        ]
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(records, handle, ensure_ascii=False, indent=2)
        return os.path.abspath(path)


@dataclass
class Session:
    started_at: datetime = field(default_factory=datetime.now)
    history: OperationHistory = field(default_factory=OperationHistory)

"""操作历史管理：记录、展示、保存与加载操作历史及历史结果。"""
import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime

import pandas as pd


@dataclass
class HistoryEntry:
    timestamp: str
    operation_type: str
    summary: str = ""
    saved_result_path: str | None = None


class OperationHistory:
    def __init__(self, max_entries: int = 100) -> None:
        if max_entries <= 0:
            raise ValueError("历史记录最大条数必须为正整数")
        self.max_entries = max_entries
        self._entries: list = []

    @property
    def entries(self) -> list:
        return list(self._entries)

    def record(self, operation_type: str, summary: str = "", saved_result_path: str | None = None) -> HistoryEntry:
        entry = HistoryEntry(
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation_type=operation_type,
            summary=summary,
            saved_result_path=saved_result_path,
        )
        self._entries.append(entry)
        overflow = len(self._entries) - self.max_entries
        if overflow > 0:
            del self._entries[:overflow]
        return entry

    def get(self, index: int) -> HistoryEntry:
        if index < 1 or index > len(self._entries):
            raise ValueError("历史记录编号不存在")
        return self._entries[index - 1]

    def format_lines(self) -> list:
        lines = []
        for index, entry in enumerate(self._entries, 1):
            line = f"{index}. [{entry.timestamp}] {entry.operation_type}"
            if entry.summary:
                line += f" - {entry.summary}"
            if entry.saved_result_path:
                line += f" （结果：{entry.saved_result_path}）"
            lines.append(line)
        return lines

    def save_to_json(self, path: str) -> str:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        data = {
            "maxEntries": self.max_entries,
            "entries": [asdict(entry) for entry in self._entries],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        return path

    def load_from_json(self, path: str) -> int:
        cleaned = path.strip().strip('"')
        if not os.path.isfile(cleaned):
            raise ValueError(f"历史记录文件不存在：{cleaned}")
        try:
            with open(cleaned, encoding="utf-8") as handle:
                data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError("历史记录文件不是有效的JSON格式") from exc
        items = data.get("entries") if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise ValueError("历史记录文件格式不正确")
        entries = []
        for item in items:
            if not isinstance(item, dict):
                raise ValueError("历史记录文件格式不正确")
            entries.append(HistoryEntry(
                timestamp=str(item.get("timestamp", "")),
                operation_type=str(item.get("operation_type", "")),
                summary=str(item.get("summary", "")),
                saved_result_path=item.get("saved_result_path"),
            ))
        self._entries = entries[-self.max_entries:]
        return len(self._entries)


def save_result(df: pd.DataFrame, output_dir: str, operation_name: str) -> str:
    """将处理结果保存为Excel文件，返回文件路径。"""
    os.makedirs(output_dir, exist_ok=True)
    safe_name = re.sub(r'[\\/:*?"<>|\s]+', "_", operation_name).strip("._") or "结果"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path = os.path.join(output_dir, f"{safe_name}_{timestamp}.xlsx")
    df.to_excel(path, index=False)
    return path


def load_result(path: str) -> pd.DataFrame:
    if not path or not os.path.isfile(path):
        raise ValueError("历史结果文件不存在")
    try:
        return pd.read_excel(path)
    except Exception as exc:
        raise ValueError(f"读取历史结果失败：{exc}") from exc

"""操作历史管理模块。

记录操作历史，支持历史结果的保存、加载与查看。历史记录以 JSON 索引文件持久化，
结果数据保存为 Excel（DataFrame）或 JSON（字典）文件。
"""
import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import List, Optional, Union

import pandas as pd

INDEX_FILE_NAME = "history_index.json"


@dataclass
class HistoryEntry:
    """历史记录条目。"""
    operation_type: str
    timestamp: str
    saved_file_path: str


class OperationHistory:
    """操作历史记录器（最多保留 max_entries 条）。"""

    def __init__(self, storage_dir: str, max_entries: int = 50):
        if max_entries < 1:
            raise ValueError("历史记录上限必须为正整数。")
        self.storage_dir = os.path.abspath(storage_dir)
        self.max_entries = max_entries
        self.index_path = os.path.join(self.storage_dir, INDEX_FILE_NAME)
        self.entries: List[HistoryEntry] = []
        os.makedirs(self.storage_dir, exist_ok=True)
        self._load_index()

    def _load_index(self) -> None:
        if not os.path.isfile(self.index_path):
            return
        try:
            with open(self.index_path, "r", encoding="utf-8") as handle:
                raw = json.load(handle)
            self.entries = [HistoryEntry(**item) for item in raw][-self.max_entries:]
        except (OSError, ValueError, TypeError, KeyError):
            self.entries = []

    def _save_index(self) -> None:
        with open(self.index_path, "w", encoding="utf-8") as handle:
            json.dump([asdict(entry) for entry in self.entries], handle,
                      ensure_ascii=False, indent=2)

    def _save_result(self, result: Union[pd.DataFrame, dict], operation_type: str) -> str:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        if isinstance(result, pd.DataFrame):
            path = os.path.join(self.storage_dir, f"result_{stamp}.xlsx")
            result.to_excel(path, index=False)
        elif isinstance(result, dict):
            path = os.path.join(self.storage_dir, f"result_{stamp}.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(result, handle, ensure_ascii=False, indent=2, default=str)
        else:
            raise TypeError(f"不支持保存的结果类型：{operation_type}")
        return path

    def record(self, operation_type: str, result: Optional[Union[pd.DataFrame, dict]] = None,
               saved_path: str = "") -> HistoryEntry:
        """记录一次操作；如提供 result 则保存结果文件。"""
        file_path = saved_path
        if result is not None:
            file_path = self._save_result(result, operation_type)
        entry = HistoryEntry(
            operation_type=operation_type,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            saved_file_path=file_path,
        )
        self.entries.append(entry)
        while len(self.entries) > self.max_entries:
            old = self.entries.pop(0)
            old_path = os.path.abspath(old.saved_file_path) if old.saved_file_path else ""
            if old_path.startswith(self.storage_dir + os.sep) and os.path.isfile(old_path):
                try:
                    os.remove(old_path)
                except OSError:
                    pass
        self._save_index()
        return entry

    def list_entries(self) -> List[HistoryEntry]:
        """返回全部历史记录（按时间先后排序）。"""
        return list(self.entries)

    def load_result(self, index: int):
        """加载第 index 条（从 0 开始）记录保存的结果。

        返回 DataFrame（Excel 结果）、dict（JSON 结果）或 None（无保存结果）。
        """
        entry = self.entries[index]
        path = entry.saved_file_path
        if not path or not os.path.isfile(path):
            return None
        lower = path.lower()
        if lower.endswith(".xlsx"):
            return pd.read_excel(path)
        if lower.endswith(".json"):
            with open(path, "r", encoding="utf-8") as handle:
                return json.load(handle)
        return None

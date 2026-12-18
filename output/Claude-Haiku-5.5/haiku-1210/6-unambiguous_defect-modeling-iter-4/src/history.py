"""操作历史记录、结果保存与加载。"""

import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import List

import pandas as pd


@dataclass
class HistoryEntry:
    operation_name: str
    timestamp: str
    result_path: str = ""


class OperationHistory:
    """操作历史管理，最多保留 max_entries 条记录。"""

    def __init__(self, max_entries=100, results_dir=os.path.join("output", "results")):
        if max_entries < 1:
            raise ValueError("历史记录上限必须为正整数。")
        self.max_entries = max_entries
        self.results_dir = results_dir
        self._entries: List[HistoryEntry] = []

    def __len__(self):
        return len(self._entries)

    def _trim(self):
        overflow = len(self._entries) - self.max_entries
        if overflow > 0:
            del self._entries[:overflow]

    def record(self, operation_name, result_path=""):
        entry = HistoryEntry(
            operation_name=operation_name,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            result_path=result_path or "",
        )
        self._entries.append(entry)
        self._trim()
        return entry

    def entries(self):
        return list(self._entries)

    def save_result(self, df, operation_name):
        """将结果保存为 CSV 文件，返回绝对路径。"""
        os.makedirs(self.results_dir, exist_ok=True)
        safe = re.sub(r"[^\w\u4e00-\u9fff]+", "_", operation_name).strip("_") or "result"
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.abspath(os.path.join(self.results_dir, f"{stamp}_{safe}.csv"))
        df.to_csv(path, index=False, encoding="utf-8-sig")
        return path

    @staticmethod
    def load_result(path):
        """加载已保存的结果 CSV。"""
        return pd.read_csv(path, encoding="utf-8-sig")

    def save_to_file(self, path):
        """将历史记录保存为 JSON 文件，返回记录条数。"""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        data = [asdict(e) for e in self._entries]
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        return len(data)

    def load_from_file(self, path):
        """从 JSON 文件加载历史记录（替换当前记录），返回记录条数。"""
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式不正确。")
        try:
            entries = [HistoryEntry(**item) for item in data]
        except (TypeError, KeyError) as exc:
            raise ValueError("历史记录文件内容不完整。") from exc
        self._entries = entries
        self._trim()
        return len(self._entries)

"""操作历史记录：结果保存、加载与展示。"""
import json
import os
from datetime import datetime

import pandas as pd

from models import HistoryEntry


class OperationHistory:
    """操作历史，最多保留 max_entries 条记录；结果数据以 CSV 保存。"""

    def __init__(self, max_entries=100, results_dir="results"):
        if max_entries < 1:
            raise ValueError("历史记录上限必须为正整数")
        self.max_entries = max_entries
        self.maxEntries = max_entries
        self.results_dir = results_dir
        self._entries = []

    def __len__(self):
        return len(self._entries)

    def add(self, operation_type, result_snapshot, result_df=None):
        """添加一条历史记录；若提供结果 DataFrame 则保存为 CSV。"""
        timestamp = datetime.now()
        data_path = ""
        if result_df is not None:
            os.makedirs(self.results_dir, exist_ok=True)
            file_name = f"result_{timestamp.strftime('%Y%m%d_%H%M%S_%f')}.csv"
            data_path = os.path.abspath(os.path.join(self.results_dir, file_name))
            result_df.to_csv(data_path, index=False, encoding="utf-8-sig")
        entry = HistoryEntry(timestamp=timestamp,
                             operationType=operation_type,
                             resultSnapshot=result_snapshot,
                             dataPath=data_path)
        self._entries.append(entry)
        while len(self._entries) > self.max_entries:
            self._entries.pop(0)
        return entry

    def entries(self):
        """返回所有历史记录的副本。"""
        return list(self._entries)

    def load_result(self, index):
        """读取指定历史记录（0 起始）保存的结果数据。"""
        if index < 0 or index >= len(self._entries):
            raise ValueError("历史记录编号无效")
        entry = self._entries[index]
        if not entry.dataPath:
            raise ValueError("该历史记录没有保存结果数据")
        if not os.path.isfile(entry.dataPath):
            raise ValueError(f"结果文件不存在：{entry.dataPath}")
        return pd.read_csv(entry.dataPath, encoding="utf-8-sig")

    def clear(self):
        self._entries = []

    def save(self, file_path):
        """将历史记录保存为 JSON 文件。"""
        data = {
            "maxEntries": self.max_entries,
            "entries": [
                {
                    "timestamp": e.timestamp.isoformat(),
                    "operationType": e.operationType,
                    "resultSnapshot": e.resultSnapshot,
                    "dataPath": e.dataPath,
                }
                for e in self._entries
            ],
        }
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        try:
            with open(file_path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            raise ValueError(f"历史记录保存失败：{exc}") from exc
        return file_path

    def load(self, file_path):
        """从 JSON 文件加载历史记录，返回加载的记录数。"""
        try:
            with open(file_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"历史记录文件读取失败：{exc}") from exc
        items = data.get("entries") if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise ValueError("历史记录文件格式不正确")
        entries = []
        for item in items:
            try:
                entries.append(HistoryEntry(
                    timestamp=datetime.fromisoformat(item["timestamp"]),
                    operationType=str(item["operationType"]),
                    resultSnapshot=str(item.get("resultSnapshot", "")),
                    dataPath=str(item.get("dataPath", "")),
                ))
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"历史记录条目格式不正确：{exc}") from exc
        self._entries = entries[-self.max_entries:]
        return len(self._entries)

"""操作历史记录、结果保存与加载模块。"""
import json
import os
from dataclasses import dataclass
from datetime import datetime

import pandas as pd


@dataclass
class HistoryEntry:
    timestamp: str
    operation_type: str
    description: str = ""
    saved_result: str = ""
    result: object = None  # pandas.DataFrame 或 None，不参与序列化


class OperationHistory:
    """操作历史：固定容量，超出时淘汰最早的记录。"""

    def __init__(self, max_entries=50):
        if max_entries < 1:
            raise ValueError("历史记录容量必须大于 0。")
        self.max_entries = max_entries
        self._entries = []

    def __len__(self):
        return len(self._entries)

    def _append(self, entry):
        self._entries.append(entry)
        while len(self._entries) > self.max_entries:
            self._entries.pop(0)

    def add(self, operation_type, description="", result=None):
        entry = HistoryEntry(
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation_type=operation_type,
            description=description,
            result=result if isinstance(result, pd.DataFrame) else None,
        )
        self._append(entry)
        return entry

    def entries(self):
        return list(self._entries)

    def get(self, index):
        """按 1 开始的编号获取记录。"""
        if not 1 <= index <= len(self._entries):
            raise IndexError(f"历史记录编号无效，请输入 1 到 {len(self._entries)} 之间的编号。")
        return self._entries[index - 1]

    def save_result(self, index, directory):
        """将指定记录的结果保存为 CSV，返回文件路径。"""
        entry = self.get(index)
        if entry.result is None:
            raise ValueError("该记录没有可保存的结果数据。")
        os.makedirs(directory, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d%H%M%S")
        path = os.path.join(directory, f"history_{index}_{stamp}.csv")
        counter = 1
        base = os.path.splitext(path)[0]
        while os.path.exists(path):
            path = f"{base}_{counter}.csv"
            counter += 1
        entry.result.to_csv(path, index=False, encoding="utf-8-sig")
        entry.saved_result = os.path.abspath(path)
        return entry.saved_result

    @staticmethod
    def load_result(file_path):
        """加载已保存的结果文件（CSV 或 Excel）。"""
        if not os.path.isfile(file_path):
            raise FileNotFoundError(f"文件不存在：{file_path}")
        ext = os.path.splitext(file_path)[1].lower()
        if ext == ".csv":
            return pd.read_csv(file_path, encoding="utf-8-sig")
        if ext in (".xlsx", ".xls"):
            return pd.read_excel(file_path)
        raise ValueError("结果文件仅支持 .csv、.xlsx 或 .xls 格式。")

    def save_history(self, file_path):
        """将历史记录清单（不含结果数据）保存为 JSON。"""
        data = [
            {
                "timestamp": e.timestamp,
                "operation_type": e.operation_type,
                "description": e.description,
                "saved_result": e.saved_result,
            }
            for e in self._entries
        ]
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return os.path.abspath(file_path)

    def load_history(self, file_path):
        """从 JSON 加载历史记录清单，追加到当前历史中，返回加载条数。"""
        if not os.path.isfile(file_path):
            raise FileNotFoundError(f"文件不存在：{file_path}")
        with open(file_path, "r", encoding="utf-8") as f:
            try:
                items = json.load(f)
            except json.JSONDecodeError as exc:
                raise ValueError("历史记录文件不是有效的 JSON 格式。") from exc
        if not isinstance(items, list):
            raise ValueError("历史记录文件格式不正确。")
        count = 0
        for item in items:
            if not isinstance(item, dict):
                continue
            self._append(HistoryEntry(
                timestamp=str(item.get("timestamp", "")),
                operation_type=str(item.get("operation_type", "")),
                description=str(item.get("description", "")),
                saved_result=str(item.get("saved_result", "")),
            ))
            count += 1
        return count

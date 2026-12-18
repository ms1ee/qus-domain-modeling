"""操作历史记录与结果保存模块。"""
import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime

import data_io


@dataclass
class HistoryRecord:
    timestamp: str
    operation_type: str
    result_path: str


class OperationHistory:
    """操作历史，超过 max_entries 时自动丢弃最早的记录。"""

    def __init__(self, max_entries=50):
        if not isinstance(max_entries, int) or max_entries < 1:
            raise ValueError("历史记录上限必须为正整数。")
        self.max_entries = max_entries
        self._records = []

    def _trim(self):
        overflow = len(self._records) - self.max_entries
        if overflow > 0:
            del self._records[:overflow]

    def add(self, operation_type, result_path=""):
        record = HistoryRecord(
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation_type=operation_type,
            result_path=result_path or "",
        )
        self._records.append(record)
        self._trim()
        return record

    def records(self):
        return list(self._records)

    def get(self, index):
        return self._records[index]

    def __len__(self):
        return len(self._records)

    def set_max_entries(self, max_entries):
        if not isinstance(max_entries, int) or max_entries < 1:
            raise ValueError("历史记录上限必须为正整数。")
        self.max_entries = max_entries
        self._trim()

    def save(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump([asdict(r) for r in self._records], f, ensure_ascii=False, indent=2)

    def load(self, path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"无法读取历史文件：{exc}")
        if not isinstance(data, list):
            raise ValueError("历史文件格式不正确。")
        records = []
        for item in data:
            if not isinstance(item, dict) or "operation_type" not in item:
                raise ValueError("历史文件格式不正确。")
            records.append(HistoryRecord(
                str(item.get("timestamp", "")),
                str(item["operation_type"]),
                str(item.get("result_path", "")),
            ))
        self._records = records
        self._trim()
        return len(self._records)


def save_result_file(df, output_dir, operation_name, ext=".xlsx"):
    """保存操作结果到输出目录，返回文件绝对路径。"""
    os.makedirs(output_dir, exist_ok=True)
    safe = re.sub(r'[\\/:*?"<>|\s]+', "_", operation_name).strip("_") or "结果"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path = os.path.abspath(os.path.join(output_dir, f"{safe}_{stamp}{ext}"))
    data_io.save_dataframe(df, path)
    return path

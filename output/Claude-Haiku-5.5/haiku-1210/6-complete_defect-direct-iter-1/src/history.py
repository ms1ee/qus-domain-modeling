"""Operation history records and saving/loading of results."""
import json
import os
import re
from datetime import datetime

import pandas as pd

from .data_io import DataIOError

RECORD_KEYS = ("编号", "时间", "操作", "说明", "结果文件")


class HistoryManager:
    def __init__(self, results_dir="results"):
        self.results_dir = results_dir
        self.records = []
        self._next_id = 1

    def add_record(self, operation, description, result_path=None):
        record = {
            "编号": self._next_id,
            "时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": operation,
            "说明": description,
            "结果文件": result_path or "",
        }
        self._next_id += 1
        self.records.append(record)
        return record

    def clear(self):
        self.records = []
        self._next_id = 1

    def save_result(self, df, name):
        """Save a DataFrame as an .xlsx file in the results directory. Returns absolute path."""
        os.makedirs(self.results_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        safe = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name)).strip("_") or "result"
        path = os.path.join(self.results_dir, f"{stamp}_{safe}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="结果", index=False)
        return os.path.abspath(path)

    def load_result(self, path):
        """Load a previously saved result file for display."""
        if not os.path.isfile(path):
            raise DataIOError(f"结果文件不存在: {path}")
        try:
            return pd.read_excel(path, sheet_name=0, engine="openpyxl")
        except Exception as exc:
            raise DataIOError(f"读取结果文件失败: {exc}") from exc

    def save_history(self, path):
        data = {"version": 1, "records": self.records}
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        return os.path.abspath(path)

    def load_history(self, path):
        if not os.path.isfile(path):
            raise DataIOError(f"历史记录文件不存在: {path}")
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            raise DataIOError(f"历史记录文件格式错误: {exc}") from exc
        records = data.get("records") if isinstance(data, dict) else data
        if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
            raise DataIOError("历史记录文件内容无效。")
        normalized = []
        for index, record in enumerate(records, 1):
            item = {key: record.get(key, "") for key in RECORD_KEYS}
            if not isinstance(item["编号"], int):
                item["编号"] = index
            normalized.append(item)
        self.records = normalized
        self._next_id = max((r["编号"] for r in normalized), default=0) + 1
        return len(normalized)

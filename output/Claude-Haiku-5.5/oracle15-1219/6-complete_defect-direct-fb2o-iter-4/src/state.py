"""Application state and operation history management."""
import os
import pickle
from datetime import datetime

import pandas as pd


class HistoryManager:
    """Stores operation results and supports viewing, saving and loading them."""

    def __init__(self):
        self.records = []

    def _next_id(self):
        return max((r["id"] for r in self.records), default=0) + 1

    def add(self, operation, summary, result):
        record = {
            "id": self._next_id(),
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result": result,
        }
        self.records.append(record)
        return record["id"]

    def get(self, record_id):
        for record in self.records:
            if record["id"] == record_id:
                return record
        raise ValueError(f"未找到编号为 {record_id} 的历史记录。")

    def clear(self):
        self.records = []

    def save(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump(self.records, f)
        return len(self.records)

    def load(self, path):
        if not os.path.isfile(path):
            raise ValueError("历史记录文件不存在。")
        try:
            with open(path, "rb") as f:
                loaded = pickle.load(f)
        except Exception:
            raise ValueError("历史记录文件无法读取，格式可能不正确。")
        if not isinstance(loaded, list) or not all(isinstance(r, dict) for r in loaded):
            raise ValueError("历史记录文件格式不正确。")
        for record in loaded:
            new_record = dict(record)
            new_record["id"] = self._next_id()
            self.records.append(new_record)
        return len(loaded)


class AppState:
    """Holds imported workbook data, the working dataset and formatting rules."""

    def __init__(self):
        self.file_path = None
        self.sheet_names = []
        self.loaded_sheets = {}
        self.active_sheet = None
        self.base_df = None
        self.df = None
        self.preview_rows = 5
        self.format_rules = []
        self.history = HistoryManager()

    def require_data(self):
        if self.df is None:
            raise ValueError("尚未导入数据，请先执行「数据导入」。")
        return self.df

    def set_active_sheet(self, name):
        if name not in self.loaded_sheets:
            raise ValueError(f"工作表 '{name}' 未被导入。")
        self.active_sheet = name
        self.base_df = self.loaded_sheets[name].copy()
        self.df = self.base_df.copy()

    def working_frame(self):
        if self.df is None:
            return pd.DataFrame()
        return self.df

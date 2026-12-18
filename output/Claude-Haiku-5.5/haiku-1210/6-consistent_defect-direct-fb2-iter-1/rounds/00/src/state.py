"""应用状态管理：数据集、格式化规则与操作历史。"""

import datetime as dt
import json
import os

from src.data_io import load_table_file, save_table_file

DEFAULT_OUTPUT_DIR = "outputs"
HISTORY_FILE_NAME = "history.json"


class AppState:
    """保存当前会话的数据集、格式化规则及操作历史。"""

    def __init__(self, output_dir=DEFAULT_OUTPUT_DIR):
        self.output_dir = output_dir
        self.source_path = None
        self.datasets = {}
        self.current_sheet = None
        self.formatting_config = {}
        self.history = []
        self._load_history()

    @property
    def history_path(self):
        return os.path.join(self.output_dir, HISTORY_FILE_NAME)

    def has_data(self):
        return self.current_sheet is not None and self.current_sheet in self.datasets

    def get_df(self):
        return self.datasets[self.current_sheet] if self.has_data() else None

    def set_df(self, df):
        if not self.has_data():
            raise ValueError("当前没有可更新的数据。")
        self.datasets[self.current_sheet] = df

    def load_workbook(self, path, sheets):
        """替换当前数据集为从 Excel 导入的工作表。"""
        self.source_path = path
        self.datasets = dict(sheets)
        self.current_sheet = next(iter(self.datasets)) if self.datasets else None

    def add_dataset(self, name, df):
        """新增数据集并切换为当前数据集。"""
        self.datasets[name] = df
        self.current_sheet = name

    def next_history_id(self):
        return max((int(entry["id"]) for entry in self.history), default=0) + 1

    def find_history(self, entry_id):
        for entry in self.history:
            if int(entry["id"]) == int(entry_id):
                return entry
        return None

    def record(self, operation, summary, result=None):
        """记录一次操作历史；若提供 result，则同时保存结果文件。"""
        entry_id = self.next_history_id()
        now = dt.datetime.now()
        entry = {
            "id": entry_id,
            "time": now.strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result_file": None,
        }
        if result is not None:
            stamp = now.strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.output_dir, f"result_{entry_id:04d}_{stamp}.xlsx")
            save_table_file(result, path)
            entry["result_file"] = os.path.abspath(path)
        self.history.append(entry)
        self._save_history()
        return entry

    def load_history_result(self, entry):
        """读取历史记录对应的结果文件。"""
        path = entry.get("result_file")
        if not path or not os.path.isfile(path):
            raise FileNotFoundError("结果文件不存在或已被移动。")
        return load_table_file(path)

    def _load_history(self):
        if not os.path.isfile(self.history_path):
            return
        try:
            with open(self.history_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, list):
                self.history = data
        except (OSError, json.JSONDecodeError):
            self.history = []

    def _save_history(self):
        os.makedirs(self.output_dir, exist_ok=True)
        with open(self.history_path, "w", encoding="utf-8") as handle:
            json.dump(self.history, handle, ensure_ascii=False, indent=2)

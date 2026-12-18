"""操作历史记录模块：记录操作、保存与加载历史结果。"""

import json
import os
from datetime import datetime

import pandas as pd

INDEX_FILE_NAME = "history.json"


class OperationHistory:
    def __init__(self, results_dir, session_id, max_entries=50):
        if max_entries < 1:
            raise ValueError("历史记录上限必须为正整数。")
        self.results_dir = os.path.abspath(results_dir)
        self.session_id = session_id
        self.max_entries = max_entries
        self.index_path = os.path.join(self.results_dir, INDEX_FILE_NAME)
        self.entries = []
        os.makedirs(self.results_dir, exist_ok=True)
        self._load_index()

    def add(self, operation_type, summary, df=None, saved_path=None) -> dict:
        """记录一次操作。若提供 df，则将结果保存为 CSV 并记录路径。"""
        now = datetime.now()
        if df is not None:
            file_name = f"{self.session_id}_{now:%Y%m%d_%H%M%S_%f}.csv"
            saved_path = os.path.join(self.results_dir, file_name)
            df.to_csv(saved_path, index=False, encoding="utf-8-sig")
        entry = {
            "timestamp": now.isoformat(timespec="seconds"),
            "session_id": self.session_id,
            "operation_type": operation_type,
            "summary": summary,
            "saved_path": saved_path,
        }
        self.entries.append(entry)
        while len(self.entries) > self.max_entries:
            removed = self.entries.pop(0)
            self._remove_managed_file(removed.get("saved_path"))
        self.save_index()
        return entry

    def _remove_managed_file(self, path):
        if not path:
            return
        absolute = os.path.abspath(path)
        if absolute.startswith(self.results_dir + os.sep) and os.path.isfile(absolute):
            try:
                os.remove(absolute)
            except OSError:
                pass

    def save_index(self):
        with open(self.index_path, "w", encoding="utf-8") as handle:
            json.dump(self.entries, handle, ensure_ascii=False, indent=2)

    def _load_index(self):
        if not os.path.isfile(self.index_path):
            return
        try:
            with open(self.index_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, list):
                self.entries = [item for item in data if isinstance(item, dict)]
        except (OSError, json.JSONDecodeError):
            self.entries = []

    def get_entry(self, index) -> dict:
        """按 1 起始的编号获取历史记录。"""
        if not 1 <= index <= len(self.entries):
            raise ValueError("历史记录编号超出范围。")
        return self.entries[index - 1]

    def load_result(self, index) -> pd.DataFrame:
        """加载某条历史记录保存的结果数据。"""
        entry = self.get_entry(index)
        path = entry.get("saved_path")
        if not path or not os.path.isfile(path):
            raise ValueError("该历史记录没有可用的结果文件。")
        return pd.read_csv(path, encoding="utf-8-sig")

"""Operation history recording, result saving and loading."""

import datetime
import json
import os

import pandas as pd


class HistoryManager:
    """Keeps an operation log in an index file and stores saved results as CSV files."""

    def __init__(self, base_dir="pp_history"):
        self.base_dir = base_dir
        self.index_path = os.path.join(base_dir, "index.json")
        self.records = self._load_index()

    def _load_index(self):
        if not os.path.isfile(self.index_path):
            return []
        try:
            with open(self.index_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def _save_index(self):
        os.makedirs(self.base_dir, exist_ok=True)
        with open(self.index_path, "w", encoding="utf-8") as f:
            json.dump(self.records, f, ensure_ascii=False, indent=2)

    def _next_id(self):
        return max((int(r.get("id", 0)) for r in self.records), default=0) + 1

    def log(self, operation, summary=""):
        """Record an operation without saving data."""
        record = {
            "id": self._next_id(),
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result_file": None,
        }
        self.records.append(record)
        try:
            self._save_index()
        except OSError:
            pass
        return record

    def save_result(self, df, operation, summary=""):
        """Save a DataFrame as a historical result and record it."""
        os.makedirs(self.base_dir, exist_ok=True)
        rid = self._next_id()
        file_name = f"result_{rid:04d}.csv"
        df.to_csv(os.path.join(self.base_dir, file_name), index=False, encoding="utf-8-sig")
        record = {
            "id": rid,
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result_file": file_name,
        }
        self.records.append(record)
        self._save_index()
        return record

    def list_records(self):
        return list(self.records)

    def get_record(self, record_id):
        for record in self.records:
            if int(record.get("id", -1)) == int(record_id):
                return record
        raise ValueError(f"未找到编号为 {record_id} 的历史记录。")

    def load_result(self, record_id):
        record = self.get_record(record_id)
        if not record.get("result_file"):
            raise ValueError("该记录没有保存的结果数据。")
        path = os.path.join(self.base_dir, record["result_file"])
        if not os.path.isfile(path):
            raise ValueError(f"结果文件缺失：{path}")
        return pd.read_csv(path, encoding="utf-8-sig")

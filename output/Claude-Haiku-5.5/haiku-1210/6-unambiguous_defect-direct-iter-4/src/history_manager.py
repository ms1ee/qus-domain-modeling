"""Operation history recording, and saving / loading of historical results."""
import datetime as dt
import json
import os

import pandas as pd


class HistoryManager:
    def __init__(self, base_dir):
        self.base_dir = base_dir
        self.results_dir = os.path.join(base_dir, "results")
        self.history_file = os.path.join(base_dir, "history.json")
        self.records = []
        self._load()

    def _load(self):
        if not os.path.isfile(self.history_file):
            return
        try:
            with open(self.history_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                self.records = data
        except (OSError, json.JSONDecodeError):
            print("警告：历史记录文件读取失败，已忽略历史记录。")

    def _save(self):
        try:
            os.makedirs(self.base_dir, exist_ok=True)
            with open(self.history_file, "w", encoding="utf-8") as f:
                json.dump(self.records, f, ensure_ascii=False, indent=2)
        except OSError:
            print("警告：历史记录保存失败。")

    def _next_id(self):
        return max((int(r.get("id", 0)) for r in self.records), default=0) + 1

    def add(self, operation, detail="", df=None):
        """Record an operation; if df is given, its result is saved as a CSV file."""
        rid = self._next_id()
        result_file = None
        if df is not None:
            try:
                os.makedirs(self.results_dir, exist_ok=True)
                result_file = os.path.join(self.results_dir, f"result_{rid}.csv")
                df.to_csv(result_file, index=False, encoding="utf-8-sig")
            except OSError:
                print("警告：历史结果文件保存失败。")
                result_file = None
        record = {
            "id": rid,
            "time": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "detail": detail,
            "result_file": result_file,
        }
        self.records.append(record)
        self._save()
        return record

    def get(self, record_id):
        for rec in self.records:
            if int(rec.get("id", -1)) == int(record_id):
                return rec
        return None

    def load_result(self, record_id):
        """Load the saved result DataFrame of a history record."""
        rec = self.get(record_id)
        if rec is None:
            raise KeyError(f"不存在编号为 {record_id} 的历史记录。")
        path = rec.get("result_file")
        if not path or not os.path.isfile(path):
            raise FileNotFoundError("该历史记录没有可用的结果文件。")
        return pd.read_csv(path, encoding="utf-8-sig")

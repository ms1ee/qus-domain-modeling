"""操作历史管理：记录操作、保存结果数据、加载历史结果。"""
import datetime
import json
import os

import pandas as pd


class HistoryManager:
    """历史记录保存在 base_dir 下：index.json 保存索引，result_<编号>.csv 保存结果数据。"""

    def __init__(self, base_dir="history"):
        self.base_dir = os.path.abspath(base_dir)
        self.index_file = os.path.join(self.base_dir, "index.json")
        self.records = []
        self._load_index()

    def _load_index(self):
        if os.path.isfile(self.index_file):
            try:
                with open(self.index_file, "r", encoding="utf-8") as f:
                    self.records = json.load(f)
            except (OSError, json.JSONDecodeError):
                self.records = []

    def _save_index(self):
        os.makedirs(self.base_dir, exist_ok=True)
        with open(self.index_file, "w", encoding="utf-8") as f:
            json.dump(self.records, f, ensure_ascii=False, indent=2)

    def _next_id(self):
        return max((r["id"] for r in self.records), default=0) + 1

    def add(self, operation, summary, df=None):
        """新增一条历史记录；若提供 df，则同时保存结果数据。返回记录编号。"""
        rid = self._next_id()
        record = {
            "id": rid,
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": str(summary),
            "file": None,
        }
        os.makedirs(self.base_dir, exist_ok=True)
        if df is not None:
            fname = f"result_{rid}.csv"
            df.to_csv(os.path.join(self.base_dir, fname), index=False, encoding="utf-8-sig")
            record["file"] = fname
        self.records.append(record)
        self._save_index()
        return rid

    def list_records(self):
        return list(self.records)

    def get_record(self, rid):
        for record in self.records:
            if record["id"] == rid:
                return record
        raise KeyError(f"不存在编号为 {rid} 的历史记录。")

    def load_result(self, rid):
        """加载历史记录保存的结果数据为 DataFrame。"""
        record = self.get_record(rid)
        if not record.get("file"):
            raise ValueError("该历史记录没有保存数据结果。")
        path = os.path.join(self.base_dir, record["file"])
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史结果文件缺失：{path}")
        return pd.read_csv(path, encoding="utf-8-sig")

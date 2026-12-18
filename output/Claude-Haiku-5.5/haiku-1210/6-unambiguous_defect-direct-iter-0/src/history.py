"""操作历史记录模块：记录操作、保存/加载历史结果。"""

import datetime
import json
import os

import pandas as pd


class HistoryManager:
    """管理操作历史记录，结果以 CSV 保存在存储目录中。"""

    def __init__(self, store_dir="history_store"):
        self.store_dir = store_dir
        self.index_path = os.path.join(store_dir, "history.json")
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
        os.makedirs(self.store_dir, exist_ok=True)
        with open(self.index_path, "w", encoding="utf-8") as f:
            json.dump(self.records, f, ensure_ascii=False, indent=2, default=str)

    def add(self, operation, params, summary, result_df=None):
        """新增一条历史记录；若提供结果 DataFrame 则同时保存为 CSV。"""
        new_id = max((r["id"] for r in self.records), default=0) + 1
        record = {
            "id": new_id,
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "params": params or {},
            "summary": summary,
            "result_file": None,
        }
        if result_df is not None:
            os.makedirs(self.store_dir, exist_ok=True)
            file_name = f"result_{new_id}.csv"
            result_df.to_csv(os.path.join(self.store_dir, file_name),
                             index=False, encoding="utf-8-sig")
            record["result_file"] = file_name
        self.records.append(record)
        self._save_index()
        return record

    def list_records(self):
        return list(self.records)

    def get(self, record_id):
        for record in self.records:
            if record["id"] == record_id:
                return record
        return None

    def load_result(self, record_id):
        """加载历史记录保存的结果数据。"""
        record = self.get(record_id)
        if record is None:
            raise ValueError("历史记录不存在")
        if not record.get("result_file"):
            raise ValueError("该记录没有保存结果数据")
        path = os.path.join(self.store_dir, record["result_file"])
        if not os.path.isfile(path):
            raise FileNotFoundError("结果文件已丢失")
        return pd.read_csv(path, encoding="utf-8-sig")

    def export_result(self, record_id, path):
        """将历史结果另存为 .csv 或 .xlsx 文件。"""
        df = self.load_result(record_id)
        ext = os.path.splitext(path)[1].lower()
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        if ext == ".csv":
            df.to_csv(path, index=False, encoding="utf-8-sig")
        elif ext == ".xlsx":
            df.to_excel(path, index=False, engine="openpyxl")
        else:
            raise ValueError("仅支持保存为 .csv 或 .xlsx 文件")
        return path

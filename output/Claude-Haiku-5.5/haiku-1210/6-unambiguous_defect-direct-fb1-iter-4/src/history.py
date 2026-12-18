"""操作历史记录：记录、查看、保存与加载历史结果。"""
import datetime as _dt
import json
import os

import pandas as pd


class HistoryManager:
    """基于本地目录与 index.json 的历史记录管理。"""

    def __init__(self, base_dir=".analysis_history"):
        self.base_dir = os.path.abspath(base_dir)
        self.index_path = os.path.join(self.base_dir, "index.json")
        os.makedirs(self.base_dir, exist_ok=True)
        self.entries = self._load()

    def _load(self):
        if not os.path.isfile(self.index_path):
            return []
        try:
            with open(self.index_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def _save_index(self):
        with open(self.index_path, "w", encoding="utf-8") as fh:
            json.dump(self.entries, fh, ensure_ascii=False, indent=2)

    def record(self, operation, summary, df=None):
        """记录一次操作；若提供 df 则同时保存结果为 CSV。返回记录编号。"""
        entry_id = max(e["id"] for e in self.entries) + 1 if self.entries else 1
        result_file = None
        if df is not None:
            result_file = f"result_{entry_id}.csv"
            df.to_csv(os.path.join(self.base_dir, result_file), index=False, encoding="utf-8-sig")
        self.entries.append({
            "id": entry_id,
            "time": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result_file": result_file,
        })
        self._save_index()
        return entry_id

    def list_entries(self):
        return list(self.entries)

    def get_entry(self, entry_id):
        for entry in self.entries:
            if entry["id"] == entry_id:
                return entry
        raise ValueError(f"未找到编号为 {entry_id} 的历史记录。")

    def load_result(self, entry_id):
        """加载某条历史记录保存的结果数据。"""
        entry = self.get_entry(entry_id)
        if not entry.get("result_file"):
            raise ValueError("该历史记录没有保存结果数据。")
        path = os.path.join(self.base_dir, entry["result_file"])
        if not os.path.isfile(path):
            raise ValueError("历史结果文件已丢失。")
        return pd.read_csv(path, encoding="utf-8-sig")

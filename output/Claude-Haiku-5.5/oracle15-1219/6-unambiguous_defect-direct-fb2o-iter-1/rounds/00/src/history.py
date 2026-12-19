"""操作历史记录与历史结果保存/加载模块。"""
import datetime
import json
import os

import pandas as pd


class HistoryManager:
    """管理操作历史索引（JSON）及历史结果数据（CSV）。"""

    INDEX_FILE = "index.json"

    def __init__(self, base_dir="history"):
        self.base_dir = os.path.abspath(base_dir)
        self.index_path = os.path.join(self.base_dir, self.INDEX_FILE)
        self.entries = self._load_index()

    def _load_index(self):
        if not os.path.isfile(self.index_path):
            return []
        try:
            with open(self.index_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return []
        return data if isinstance(data, list) else []

    def _save_index(self):
        os.makedirs(self.base_dir, exist_ok=True)
        with open(self.index_path, "w", encoding="utf-8") as f:
            json.dump(self.entries, f, ensure_ascii=False, indent=2)

    def _next_id(self):
        return max((e["id"] for e in self.entries), default=0) + 1

    def add_entry(self, operation, summary, df=None):
        """添加一条历史记录；提供 df 时同时保存结果数据。"""
        entry_id = self._next_id()
        entry = {
            "id": entry_id,
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result_file": None,
            "rows": None,
            "columns": None,
        }
        if df is not None:
            os.makedirs(self.base_dir, exist_ok=True)
            file_name = f"result_{entry_id}.csv"
            df.to_csv(os.path.join(self.base_dir, file_name), index=False, encoding="utf-8-sig")
            entry["result_file"] = file_name
            entry["rows"] = int(len(df))
            entry["columns"] = int(len(df.columns))
        self.entries.append(entry)
        self._save_index()
        return entry

    def get_entry(self, entry_id):
        for entry in self.entries:
            if entry["id"] == entry_id:
                return entry
        raise ValueError(f"历史记录不存在：{entry_id}。")

    def load_result(self, entry_id):
        """加载某条历史记录保存的结果数据。"""
        entry = self.get_entry(entry_id)
        if not entry.get("result_file"):
            raise ValueError("该历史记录没有保存结果数据。")
        path = os.path.join(self.base_dir, entry["result_file"])
        if not os.path.isfile(path):
            raise FileNotFoundError(f"结果文件缺失：{path}。")
        return pd.read_csv(path, encoding="utf-8-sig")

    def format_entries(self):
        """返回历史记录的文本表格。"""
        if not self.entries:
            return "暂无历史记录。"
        lines = [f"{'编号':<6}{'时间':<22}{'操作':<16}{'结果(行×列)':<16}说明"]
        for e in self.entries:
            shape = f"{e['rows']}×{e['columns']}" if e.get("result_file") else "-"
            lines.append(f"{e['id']:<6}{e['time']:<22}{e['operation']:<16}{shape:<16}{e['summary']}")
        return "\n".join(lines)

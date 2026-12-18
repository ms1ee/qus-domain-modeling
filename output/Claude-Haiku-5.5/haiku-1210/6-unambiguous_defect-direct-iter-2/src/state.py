"""会话状态与操作历史管理（历史记录的保存、加载与查看）。"""

import json
import os
from datetime import datetime

import pandas as pd


class HistoryManager:
    def __init__(self, results_dir="output/history"):
        self.results_dir = results_dir
        self.entries = []

    def _next_id(self):
        if not self.entries:
            return 1
        return max(int(entry["id"]) for entry in self.entries) + 1

    def record(self, operation, summary, result=None):
        """记录一次操作；若提供结果 DataFrame，则保存为 CSV 文件。返回记录编号。"""
        entry_id = self._next_id()
        timestamp = datetime.now()
        result_file = None
        if result is not None:
            os.makedirs(self.results_dir, exist_ok=True)
            result_file = os.path.join(
                self.results_dir,
                f"result_{entry_id}_{timestamp.strftime('%Y%m%d%H%M%S')}.csv")
            result.to_csv(result_file, index=False, encoding="utf-8-sig")
        self.entries.append({
            "id": entry_id,
            "time": timestamp.isoformat(timespec="seconds"),
            "operation": operation,
            "summary": summary,
            "result_file": result_file,
        })
        return entry_id

    def list_entries(self):
        return [dict(entry) for entry in self.entries]

    def get(self, entry_id):
        for entry in self.entries:
            if int(entry["id"]) == int(entry_id):
                return entry
        raise KeyError(f"历史记录不存在：{entry_id}")

    def load_result(self, entry_id):
        """读取某条历史记录保存的结果数据；无结果时返回 None。"""
        entry = self.get(entry_id)
        result_file = entry.get("result_file")
        if not result_file:
            return None
        if not os.path.isfile(result_file):
            raise FileNotFoundError(f"历史结果文件不存在：{result_file}")
        return pd.read_csv(result_file, encoding="utf-8-sig")

    def export_result(self, entry_id, path):
        df = self.load_result(entry_id)
        if df is None:
            raise ValueError("该历史记录没有可保存的结果数据。")
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        if path.lower().endswith(".xlsx"):
            with pd.ExcelWriter(path, engine="openpyxl") as writer:
                df.to_excel(writer, sheet_name="历史结果", index=False)
        else:
            df.to_csv(path, index=False, encoding="utf-8-sig")
        return os.path.abspath(path)

    def save_to_file(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.entries, handle, ensure_ascii=False, indent=2)
        return os.path.abspath(path)

    def load_from_file(self, path):
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式错误。")
        for item in data:
            if not isinstance(item, dict) or "id" not in item or "operation" not in item:
                raise ValueError("历史记录文件格式错误。")
        self.entries = [dict(item) for item in data]
        return len(self.entries)


class Session:
    """当前程序会话：原始工作表、当前工作数据、格式化规则与历史记录。"""

    def __init__(self):
        self.source_path = None
        self.sheets = {}
        self.current_sheet = None
        self.working = None
        self.format_rules = []
        self.history = HistoryManager()

    def reset_working(self):
        self.working = self.sheets[self.current_sheet].copy()

    def has_data(self):
        return self.working is not None

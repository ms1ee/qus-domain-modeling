"""Operation history: recording, displaying, saving and loading (results stored as CSV)."""
import json
import os
from datetime import datetime

import pandas as pd


class HistoryManager:
    """Keeps operation records; DataFrame results are saved as CSV files."""

    def __init__(self, base_dir):
        self.base_dir = os.path.abspath(base_dir)
        self.results_dir = os.path.join(self.base_dir, "results")
        os.makedirs(self.results_dir, exist_ok=True)
        self.records = []

    def _next_id(self):
        return max((r["id"] for r in self.records), default=0) + 1

    def add(self, operation, summary, result=None):
        """Add a record. Returns the new record id."""
        rid = self._next_id()
        result_file = None
        if isinstance(result, pd.DataFrame):
            result_file = os.path.join(self.results_dir, f"result_{rid}.csv")
            result.to_csv(result_file, index=False, encoding="utf-8-sig")
        record = {
            "id": rid,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result_file": result_file,
        }
        self.records.append(record)
        return rid

    def get_record(self, rid):
        for record in self.records:
            if record["id"] == rid:
                return record
        raise KeyError(f"历史记录不存在：{rid}")

    def load_result(self, rid):
        """Return the saved result DataFrame of a record, or None if it has none."""
        record = self.get_record(rid)
        result_file = record.get("result_file")
        if not result_file or not os.path.isfile(result_file):
            return None
        return pd.read_csv(result_file, encoding="utf-8-sig")

    def format_table(self):
        if not self.records:
            return "暂无历史记录。"
        lines = [f"{'编号':<6}{'时间':<22}{'操作':<16}{'保存结果':<10}摘要"]
        for r in self.records:
            has_result = "是" if r.get("result_file") else "否"
            lines.append(f"{r['id']:<6}{r['time']:<22}{r['operation']:<16}{has_result:<10}{r['summary']}")
        return "\n".join(lines)

    def save_history(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"records": self.records}, fh, ensure_ascii=False, indent=2)
        return path

    def load_history(self, path):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史记录文件不存在：{path}")
        with open(path, "r", encoding="utf-8") as fh:
            try:
                data = json.load(fh)
            except json.JSONDecodeError as exc:
                raise ValueError("历史记录文件格式错误（不是有效的 JSON）。") from exc
        records = data.get("records") if isinstance(data, dict) else None
        if not isinstance(records, list):
            raise ValueError("历史记录文件格式错误（缺少 records 列表）。")
        for record in records:
            if not isinstance(record, dict) or "id" not in record or "operation" not in record:
                raise ValueError("历史记录文件格式错误（记录字段不完整）。")
        self.records = records
        return len(records)

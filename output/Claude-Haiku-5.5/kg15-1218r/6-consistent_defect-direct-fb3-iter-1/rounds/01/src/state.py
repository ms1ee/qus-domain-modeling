"""Operation history management: record keeping, result persistence and display."""
import datetime
import json
import os

import pandas as pd

DEFAULT_HISTORY_DIR = "history_data"


class HistoryManager:
    """Stores operation records (JSON index) and result snapshots (pickle files)."""

    def __init__(self, base_dir=DEFAULT_HISTORY_DIR):
        self.base_dir = base_dir
        self.index_path = os.path.join(base_dir, "index.json")
        os.makedirs(base_dir, exist_ok=True)
        self.records = self._load_index()

    def _load_index(self):
        if not os.path.exists(self.index_path):
            return []
        try:
            with open(self.index_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def _save_index(self):
        with open(self.index_path, "w", encoding="utf-8") as fh:
            json.dump(self.records, fh, ensure_ascii=False, indent=2)

    def add(self, operation, summary, result=None):
        """Record an operation; if result is a DataFrame it is saved as well. Returns record id."""
        record_id = max((r["id"] for r in self.records), default=0) + 1
        result_file = None
        rows = None
        cols = None
        if isinstance(result, pd.DataFrame):
            result_file = f"result_{record_id}.pkl"
            result.to_pickle(os.path.join(self.base_dir, result_file))
            rows, cols = len(result), len(result.columns)
        self.records.append({
            "id": record_id,
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "rows": rows,
            "columns": cols,
            "result_file": result_file,
        })
        self._save_index()
        return record_id

    def get(self, record_id):
        for rec in self.records:
            if rec["id"] == record_id:
                return rec
        raise ValueError(f"不存在编号为 {record_id} 的历史记录。")

    def load_result(self, record_id):
        """Load the saved DataFrame of a history record."""
        rec = self.get(record_id)
        if not rec.get("result_file"):
            raise ValueError("该历史记录没有保存结果数据。")
        path = os.path.join(self.base_dir, rec["result_file"])
        if not os.path.exists(path):
            raise ValueError("历史结果文件已丢失。")
        return pd.read_pickle(path)

    def display(self, limit=None):
        """Print the history records."""
        if not self.records:
            print("暂无历史记录。")
            return
        items = self.records if limit is None else self.records[-limit:]
        print(f"{'编号':>6}  {'时间':<19}  {'操作':<12}  {'行数':>6}  {'列数':>4}  说明")
        for rec in items:
            rows = "-" if rec.get("rows") is None else rec["rows"]
            cols = "-" if rec.get("columns") is None else rec["columns"]
            print(f"{rec['id']:>6}  {rec['time']:<19}  {rec['operation']:<12}  "
                  f"{str(rows):>6}  {str(cols):>4}  {rec['summary']}")

"""Operation history: saving, listing and loading of analysis results."""

import json
import math
import os
from datetime import datetime

import numpy as np
import pandas as pd


def _jsonable(obj):
    """Convert nested objects into JSON-serialisable structures."""
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, np.generic):
        obj = obj.item()
    if obj is None or isinstance(obj, (str, bool, int)):
        return obj
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    return str(obj)


class HistoryManager:
    """Stores results in a directory and keeps an index file (index.json)."""

    def __init__(self, base_dir=None):
        self.base_dir = os.path.abspath(base_dir or os.path.join("output", "history"))
        os.makedirs(self.base_dir, exist_ok=True)
        self.index_path = os.path.join(self.base_dir, "index.json")
        self.records = self._load_index()

    def _load_index(self):
        if not os.path.isfile(self.index_path):
            return []
        try:
            with open(self.index_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def _save_index(self):
        with open(self.index_path, "w", encoding="utf-8") as handle:
            json.dump(self.records, handle, ensure_ascii=False, indent=2)

    def add(self, operation, result, summary=""):
        """Save a DataFrame (as CSV) or a dict (as JSON). Returns the new record."""
        next_id = max((r["id"] for r in self.records), default=0) + 1
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        if isinstance(result, pd.DataFrame):
            kind = "table"
            file_name = f"{next_id:04d}_{stamp}.csv"
            result.to_csv(os.path.join(self.base_dir, file_name), index=False,
                          encoding="utf-8-sig")
        else:
            kind = "json"
            file_name = f"{next_id:04d}_{stamp}.json"
            with open(os.path.join(self.base_dir, file_name), "w", encoding="utf-8") as handle:
                json.dump(_jsonable(result), handle, ensure_ascii=False, indent=2)
        record = {
            "id": next_id,
            "时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": operation,
            "类型": kind,
            "文件": file_name,
            "摘要": summary,
        }
        self.records.append(record)
        self._save_index()
        return record

    def get(self, record_id):
        for record in self.records:
            if record["id"] == record_id:
                return record
        raise KeyError(f"未找到编号为 {record_id} 的历史记录。")

    def load(self, record_id):
        """Load a saved result: a DataFrame for tables, a dict/list for JSON results."""
        record = self.get(record_id)
        path = os.path.join(self.base_dir, record["文件"])
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史结果文件缺失：{record['文件']}")
        if record["类型"] == "table":
            return pd.read_csv(path, encoding="utf-8-sig")
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)

"""操作历史记录的管理、保存与加载。"""

import datetime
import json
import math

import numpy as np
import pandas as pd

HISTORY_FILE_VERSION = 1
MAX_RECORDS_PER_FRAME = 200


def to_jsonable(obj):
    """将结果对象转换为可 JSON 序列化的结构。"""
    if isinstance(obj, pd.DataFrame):
        return {
            "rows": int(len(obj)),
            "columns": [str(c) for c in obj.columns],
            "records": to_jsonable(obj.head(MAX_RECORDS_PER_FRAME).to_dict(orient="records")),
        }
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, np.generic):
        obj = obj.item()
    if obj is None or isinstance(obj, (bool, int, str)):
        return obj
    if isinstance(obj, float):
        return None if math.isnan(obj) else obj
    return str(obj)


class HistoryManager:
    """保存每次操作的记录，并支持结果的查看、保存与加载。"""

    def __init__(self):
        self._entries = []

    @property
    def entries(self):
        return list(self._entries)

    def add(self, operation, summary, result=None):
        entry_id = len(self._entries) + 1
        self._entries.append({
            "id": entry_id,
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result": to_jsonable(result) if result is not None else None,
        })
        return entry_id

    def get(self, entry_id):
        for entry in self._entries:
            if entry["id"] == entry_id:
                return entry
        return None

    def save(self, path):
        payload = {"version": HISTORY_FILE_VERSION, "entries": self._entries}
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return path

    def load(self, path):
        with open(path, encoding="utf-8") as handle:
            payload = json.load(handle)
        entries = payload.get("entries") if isinstance(payload, dict) else None
        if not isinstance(entries, list):
            raise ValueError("历史记录文件格式不正确。")
        self._entries = entries
        return len(entries)

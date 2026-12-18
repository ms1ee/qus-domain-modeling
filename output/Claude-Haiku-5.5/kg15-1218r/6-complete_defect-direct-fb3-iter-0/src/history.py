"""Operation history management: recording, viewing, saving and loading results."""

import json
import math
import os
from datetime import datetime

import numpy as np
import pandas as pd

import exporter


class HistoryRecord:
    """A single recorded operation and its result."""

    def __init__(self, record_id, timestamp, operation, params, result):
        self.record_id = record_id
        self.timestamp = timestamp
        self.operation = operation
        self.params = params
        self.result = result

    def result_type(self):
        if isinstance(self.result, pd.DataFrame):
            return f"表格({len(self.result)}行)"
        if isinstance(self.result, dict):
            return "字典"
        return type(self.result).__name__


def _format_params(params):
    if not params:
        return ""
    return "; ".join(f"{k}={v}" for k, v in params.items())


def to_jsonable(obj):
    """Recursively convert an object into JSON-serializable built-in types."""
    if isinstance(obj, pd.DataFrame):
        return to_jsonable(obj.to_dict(orient="records"))
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_jsonable(v) for v in obj]
    if obj is None:
        return None
    if isinstance(obj, np.generic):
        obj = obj.item()
    if isinstance(obj, datetime):
        return None if pd.isna(obj) else obj.isoformat()
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, (bool, int, str)):
        return obj
    return str(obj)


class HistoryManager:
    """Keeps an in-memory list of operation records."""

    def __init__(self):
        self._records = []

    def add(self, operation, params, result):
        """Record an operation and return its record id."""
        record_id = len(self._records) + 1
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._records.append(HistoryRecord(record_id, timestamp, operation, dict(params or {}), result))
        return record_id

    def records(self):
        return list(self._records)

    def get(self, record_id):
        for record in self._records:
            if record.record_id == record_id:
                return record
        raise KeyError(f"不存在编号为 {record_id} 的历史记录")

    def summary(self):
        """Table-like summary of all records."""
        return [
            {
                "编号": r.record_id,
                "时间": r.timestamp,
                "操作": r.operation,
                "参数": _format_params(r.params),
                "结果类型": r.result_type(),
            }
            for r in self._records
        ]

    def save_result(self, record_id, path):
        """Save the result of a record to .xlsx/.csv (tables) or .json."""
        record = self.get(record_id)
        save_result_to_file(record.result, path)
        return path

    def save_log(self, path):
        """Save the history summary to a JSON log file."""
        exporter.ensure_parent_dir(path)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(to_jsonable(self.summary()), f, ensure_ascii=False, indent=2)
        return path


def save_result_to_file(result, path):
    """Save a result object to disk."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        exporter.ensure_parent_dir(path)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(to_jsonable(result), f, ensure_ascii=False, indent=2)
        return path
    if isinstance(result, pd.DataFrame):
        return exporter.save_dataframe(result, path)
    raise ValueError("该结果不是表格数据，只能保存为 .json 文件")


def load_result_from_file(path):
    """Load a previously saved result (.json -> dict/list, .xlsx/.csv -> DataFrame)."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    if ext == ".xlsx":
        return pd.read_excel(path, engine="openpyxl")
    if ext == ".csv":
        return pd.read_csv(path)
    raise ValueError("仅支持加载 .json、.xlsx 或 .csv 文件")

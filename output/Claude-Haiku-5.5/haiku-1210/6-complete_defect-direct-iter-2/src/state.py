"""Application state, operation history and history persistence."""
import datetime as dt
import json
import math
import os

import numpy as np
import pandas as pd


def to_jsonable(obj):
    """Recursively convert objects to JSON-serializable structures."""
    if obj is None or isinstance(obj, str):
        return obj
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        value = float(obj)
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    if obj is pd.NaT:
        return None
    if isinstance(obj, pd.DataFrame):
        return json.loads(obj.to_json(orient="split", date_format="iso",
                                      force_ascii=False, default_handler=str))
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, (dt.datetime, dt.date)):
        return obj.isoformat()
    return str(obj)


def _describe_result(result):
    if result is None:
        return "none", None
    if isinstance(result, pd.DataFrame):
        return "dataframe", to_jsonable(result)
    if isinstance(result, dict):
        return "dict", to_jsonable(result)
    return "text", str(result)


def payload_to_dataframe(entry):
    """Restore a DataFrame from a history entry."""
    if entry.get("result_type") != "dataframe":
        raise ValueError("该历史记录不是表格结果")
    data = entry.get("result") or {}
    return pd.DataFrame(data=data.get("data", []),
                        columns=data.get("columns"),
                        index=data.get("index"))


class AppState:
    """Holds loaded workbook data, the working dataset and history."""

    HISTORY_VERSION = 1

    def __init__(self):
        self.file_path = None
        self.sheet_names = []
        self.datasets = {}
        self.working_df = None
        self.working_name = None
        self.preview_rows = 5
        self.format_rules = []
        self.history = []
        self.output_dir = os.path.join(os.getcwd(), "output")

    def has_data(self):
        return self.working_df is not None

    def set_working(self, df, name=None):
        self.working_df = df
        if name is not None:
            self.working_name = name

    def add_history(self, operation, summary, result=None):
        result_type, payload = _describe_result(result)
        entry = {
            "id": len(self.history) + 1,
            "time": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result_type": result_type,
            "result": payload,
        }
        self.history.append(entry)
        return entry

    def save_history(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        document = {
            "version": self.HISTORY_VERSION,
            "saved_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "entries": self.history,
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(document, handle, ensure_ascii=False, indent=2)
        return path

    def load_history(self, path):
        """Load history entries from JSON and append them to current history."""
        try:
            with open(path, "r", encoding="utf-8") as handle:
                document = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"历史记录文件不是有效的JSON：{exc}") from exc
        entries = document.get("entries") if isinstance(document, dict) else document
        if not isinstance(entries, list):
            raise ValueError("历史记录文件格式不正确")
        for entry in entries:
            if not isinstance(entry, dict) or "operation" not in entry:
                raise ValueError("历史记录文件中存在格式不正确的记录")
        for entry in entries:
            entry = dict(entry)
            entry["id"] = len(self.history) + 1
            entry.setdefault("time", "")
            entry.setdefault("summary", "")
            entry.setdefault("result_type", "none")
            entry.setdefault("result", None)
            self.history.append(entry)
        return len(entries)

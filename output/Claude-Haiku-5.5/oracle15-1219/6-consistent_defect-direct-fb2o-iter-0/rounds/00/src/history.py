"""Operation history records with saving and loading."""

import json
import math
from datetime import datetime

import numpy as np
import pandas as pd


def _json_safe(obj):
    if isinstance(obj, dict):
        return {str(key): _json_safe(value) for key, value in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(value) for value in obj]
    if isinstance(obj, np.generic):
        obj = obj.item()
    if obj is None:
        return None
    if isinstance(obj, float) and math.isnan(obj):
        return None
    if isinstance(obj, (str, int, float, bool)):
        return obj
    try:
        if pd.isna(obj):
            return None
    except (TypeError, ValueError):
        pass
    return str(obj)


def _encode_result(result):
    if result is None:
        return None
    if isinstance(result, pd.DataFrame):
        rows = [[_json_safe(v) for v in row] for row in result.astype(object).values.tolist()]
        return {
            "type": "dataframe",
            "columns": [str(column) for column in result.columns],
            "data": rows,
        }
    if isinstance(result, dict):
        return {"type": "dict", "data": _json_safe(result)}
    return {"type": "text", "data": str(result)}


def _decode_result(encoded):
    if encoded is None:
        return None
    kind = encoded.get("type")
    if kind == "dataframe":
        return pd.DataFrame(encoded.get("data", []), columns=encoded.get("columns", []))
    return encoded.get("data")


class History:
    """Stores operation records and their results."""

    def __init__(self):
        self._entries = []

    def __len__(self):
        return len(self._entries)

    def add(self, operation, result=None, note=""):
        """Append a record and return its 1-based index."""
        entry = {
            "index": len(self._entries) + 1,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "note": note,
            "result": result.copy() if isinstance(result, pd.DataFrame) else result,
        }
        self._entries.append(entry)
        return entry["index"]

    def entries(self):
        """Return a shallow copy of all records."""
        return list(self._entries)

    def get(self, index):
        """Return the record with the given 1-based index."""
        if not 1 <= index <= len(self._entries):
            raise ValueError("历史记录编号无效。")
        return self._entries[index - 1]

    def save(self, path):
        """Save all records to a JSON file."""
        payload = {
            "version": 1,
            "entries": [
                {
                    "index": entry["index"],
                    "time": entry["time"],
                    "operation": entry["operation"],
                    "note": entry["note"],
                    "result": _encode_result(entry["result"]),
                }
                for entry in self._entries
            ],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)

    def load(self, path):
        """Load records from a JSON file, replacing the current records."""
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        raw_entries = payload.get("entries")
        if not isinstance(raw_entries, list):
            raise ValueError("历史文件格式不正确。")
        entries = []
        for position, raw in enumerate(raw_entries, 1):
            entries.append(
                {
                    "index": position,
                    "time": str(raw.get("time", "")),
                    "operation": str(raw.get("operation", "")),
                    "note": str(raw.get("note", "")),
                    "result": _decode_result(raw.get("result")),
                }
            )
        self._entries = entries
        return len(entries)

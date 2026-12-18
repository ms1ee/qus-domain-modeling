"""Operation history with result saving, loading and display support."""

import datetime
import json
import os

import pandas as pd

REQUIRED_KEYS = {"id", "time", "operation", "detail", "result_type", "result_file"}


class History:
    def __init__(self):
        self.entries = []
        self._results = {}
        self._next_id = 1

    def __len__(self):
        return len(self.entries)

    def add(self, operation, detail, result=None):
        entry_id = self._next_id
        self._next_id += 1
        if result is None:
            result_type = None
        elif isinstance(result, pd.DataFrame):
            result_type = "dataframe"
        else:
            result_type = "text"
            result = str(result)
        entry = {
            "id": entry_id,
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "detail": detail,
            "result_type": result_type,
            "result_file": None,
        }
        self.entries.append(entry)
        if result is not None:
            self._results[entry_id] = result
        return entry_id

    def get_entry(self, position):
        if not 1 <= position <= len(self.entries):
            raise ValueError(f"历史记录编号超出范围（1-{len(self.entries)}）。")
        return self.entries[position - 1]

    def get_result(self, entry):
        if entry["id"] in self._results:
            return self._results[entry["id"]]
        path = entry.get("result_file")
        if path and os.path.isfile(path):
            if entry.get("result_type") == "dataframe":
                return pd.read_csv(path, encoding="utf-8-sig")
            with open(path, "r", encoding="utf-8") as handle:
                return handle.read()
        raise ValueError("该历史记录没有可用的结果数据。")

    def save_result(self, entry, directory):
        result = self.get_result(entry)
        os.makedirs(directory, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        if isinstance(result, pd.DataFrame):
            path = os.path.join(directory, f"history_{entry['id']}_{stamp}.csv")
            result.to_csv(path, index=False, encoding="utf-8-sig")
        else:
            path = os.path.join(directory, f"history_{entry['id']}_{stamp}.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(str(result))
        entry["result_file"] = path
        return path

    def save_history(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        payload = {
            "version": 1,
            "saved_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "entries": self.entries,
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return path

    def load_history(self, path):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史记录文件不存在：{path}")
        with open(path, "r", encoding="utf-8") as handle:
            try:
                payload = json.load(handle)
            except json.JSONDecodeError as exc:
                raise ValueError("历史记录文件不是有效的 JSON 格式。") from exc
        entries = payload.get("entries") if isinstance(payload, dict) else None
        if not isinstance(entries, list):
            raise ValueError("历史记录文件格式不正确。")
        for entry in entries:
            if not isinstance(entry, dict) or not REQUIRED_KEYS.issubset(entry.keys()):
                raise ValueError("历史记录文件格式不正确，缺少必要字段。")
        self.entries = [dict(entry) for entry in entries]
        self._results = {}
        self._next_id = max((int(entry["id"]) for entry in self.entries), default=0) + 1
        return len(self.entries)

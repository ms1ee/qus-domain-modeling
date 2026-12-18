"""Session state management and operation history records."""
import datetime
import json
import os

import numpy as np
import pandas as pd

HISTORY_DIR = os.path.join("outputs", "history")


def _json_default(obj):
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return str(obj)


class HistoryManager:
    """Keeps an in-memory list of operation results and can persist them to disk."""

    def __init__(self):
        self._entries = []
        self._next_id = 1

    def record(self, operation, result, summary=""):
        entry = {
            "id": self._next_id,
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result": result,
        }
        self._entries.append(entry)
        self._next_id += 1
        return entry["id"]

    def entries(self):
        return list(self._entries)

    def get(self, entry_id):
        for entry in self._entries:
            if entry["id"] == entry_id:
                return entry
        return None

    def save(self, entry_id, directory=HISTORY_DIR):
        """Save a history result to a file: DataFrame -> CSV, dict -> JSON, other -> TXT."""
        entry = self.get(entry_id)
        if entry is None:
            raise KeyError(f"未找到编号为 {entry_id} 的历史记录。")
        os.makedirs(directory, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        base = f"history_{entry_id}_{stamp}"
        result = entry["result"]
        if isinstance(result, pd.DataFrame):
            path = os.path.join(directory, base + ".csv")
            result.to_csv(path, index=False, encoding="utf-8-sig")
        elif isinstance(result, dict):
            path = os.path.join(directory, base + ".json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(result, fh, ensure_ascii=False, indent=2, default=_json_default)
        else:
            path = os.path.join(directory, base + ".txt")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(str(result))
        return os.path.abspath(path)


def load_result_file(path):
    """Load a previously saved result: CSV -> DataFrame, JSON -> dict."""
    path = path.strip().strip('"').strip("'")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        return pd.read_csv(path, encoding="utf-8-sig")
    if ext == ".json":
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    raise ValueError("仅支持加载 .csv 或 .json 格式的历史结果文件。")


class Session:
    """Holds all state shared between menus."""

    def __init__(self):
        self.file_path = None
        self.workbook = {}          # sheet name -> raw DataFrame
        self.current_sheet = None
        self.df = None              # current working DataFrame
        self.format_rules = []      # recorded formatting rules, reused on export
        self.history = HistoryManager()
        self.preview_rows = 10
        self.output_dir = "outputs"

    def set_current(self, sheet_name):
        self.current_sheet = sheet_name
        self.df = self.workbook[sheet_name].copy()

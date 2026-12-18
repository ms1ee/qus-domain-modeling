"""Session state: imported data, working data, formatting rules and operation history."""

import json
import os
from datetime import datetime

import pandas as pd

HISTORY_FILE = "history.json"


class Session:
    """Holds the state shared by all menu functions."""

    def __init__(self):
        self.source_path = None
        self.sheets = {}        # sheet name -> imported (original) DataFrame
        self.active_sheet = None
        self.df = None          # current working DataFrame
        self.rules = []         # formatting rules configured by the user
        self.entries = []       # operation history entries
        self.results = {}       # entry id -> result DataFrame kept in memory
        self.save_dir = None

    def has_data(self):
        return self.df is not None

    def load_sheets(self, path, sheets):
        """Register imported worksheets and activate the first one."""
        if not sheets:
            raise ValueError("未选择任何工作表。")
        self.source_path = path
        self.sheets = dict(sheets)
        self.rules = []
        self.activate_sheet(next(iter(self.sheets)))

    def activate_sheet(self, name):
        if name not in self.sheets:
            raise ValueError(f"工作表 '{name}' 未导入。")
        self.active_sheet = name
        self.df = self.sheets[name].copy()

    def restore_original(self):
        if self.active_sheet is None:
            raise ValueError("尚未导入数据。")
        self.df = self.sheets[self.active_sheet].copy()

    def record(self, operation, summary, result=None):
        """Append a history entry; results are kept in memory and written when saved."""
        entry_id = len(self.entries) + 1
        entry = {
            "id": entry_id,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "file": None,
        }
        if result is not None:
            self.results[entry_id] = result.copy()
            entry["file"] = f"result_{entry_id}.xlsx"
        self.entries.append(entry)
        return entry_id

    def show_history(self):
        if not self.entries:
            print("暂无历史记录。")
            return
        print("历史记录:")
        for entry in self.entries:
            file_text = entry["file"] if entry["file"] else "无"
            print(f"  [{entry['id']}] {entry['time']} | {entry['operation']} | "
                  f"{entry['summary']} | 结果文件: {file_text}")

    def save_history(self, directory):
        """Save history.json and all in-memory result tables as Excel files."""
        os.makedirs(directory, exist_ok=True)
        saved = 0
        for entry_id, df in self.results.items():
            entry = self.entries[entry_id - 1]
            df.to_excel(os.path.join(directory, entry["file"]), index=False)
            saved += 1
        with open(os.path.join(directory, HISTORY_FILE), "w", encoding="utf-8") as handle:
            json.dump(self.entries, handle, ensure_ascii=False, indent=2)
        self.save_dir = directory
        return saved

    def load_history(self, directory):
        """Load history.json from a directory, replacing the current history list."""
        path = os.path.join(directory, HISTORY_FILE)
        if not os.path.isfile(path):
            raise FileNotFoundError(f"未找到历史记录文件：{path}")
        with open(path, "r", encoding="utf-8") as handle:
            entries = json.load(handle)
        self.entries = entries
        self.results = {}
        self.save_dir = directory
        return len(entries)

    def load_result(self, entry_id):
        """Return the saved result DataFrame of a history entry."""
        if entry_id < 1 or entry_id > len(self.entries):
            raise ValueError("历史记录编号不存在。")
        entry = self.entries[entry_id - 1]
        if entry_id in self.results:
            return self.results[entry_id].copy()
        if not entry.get("file") or not self.save_dir:
            raise ValueError("该历史记录没有可加载的结果文件。")
        path = os.path.join(self.save_dir, entry["file"])
        if not os.path.isfile(path):
            raise FileNotFoundError(f"结果文件不存在：{path}")
        return pd.read_excel(path)

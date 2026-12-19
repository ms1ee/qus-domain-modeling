"""Session state: working data, format rules, operation history and saved results."""
import datetime as dt
import json
import os
import re

import pandas as pd

HISTORY_FILE_NAME = "history.json"
MAX_UNDO_STEPS = 20
_FILENAME_INVALID = re.compile(r'[\\/:*?"<>|\s]+')


class SessionState:
    """Holds all state shared between menus."""

    def __init__(self, output_dir="outputs"):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)
        self.source_path = None
        self.datasets = {}
        self.sheet_names = []
        self.active_sheet = None
        self.current_df = None
        self.undo_stack = []
        self.format_rules = []
        self.history_path = os.path.join(output_dir, HISTORY_FILE_NAME)
        self.history = []
        self.load_history()

    # ---------------- working data
    def has_data(self):
        return self.current_df is not None

    def load_datasets(self, path, datasets):
        self.source_path = path
        self.datasets = datasets
        self.sheet_names = list(datasets.keys())
        self.active_sheet = self.sheet_names[0]
        self.current_df = datasets[self.active_sheet].copy()
        self.undo_stack.clear()

    def activate_sheet(self, name):
        if name not in self.datasets:
            raise KeyError(f"工作表不存在：{name}")
        self.active_sheet = name
        self.current_df = self.datasets[name].copy()
        self.undo_stack.clear()

    def set_dataframe(self, df, push_undo=True):
        if push_undo and self.current_df is not None:
            self.undo_stack.append(self.current_df)
            if len(self.undo_stack) > MAX_UNDO_STEPS:
                self.undo_stack.pop(0)
        self.current_df = df

    def undo(self):
        if not self.undo_stack:
            return False
        self.current_df = self.undo_stack.pop()
        return True

    # ---------------- history
    def log(self, operation, detail="", result_file=None):
        entry = {
            "id": len(self.history) + 1,
            "time": dt.datetime.now().isoformat(timespec="seconds"),
            "operation": operation,
            "detail": detail,
            "result_file": result_file,
        }
        self.history.append(entry)
        self.save_history()
        return entry

    def save_history(self):
        try:
            with open(self.history_path, "w", encoding="utf-8") as fh:
                json.dump(self.history, fh, ensure_ascii=False, indent=2)
        except OSError as exc:
            print(f"警告：历史记录保存失败：{exc}")

    def load_history(self):
        if not os.path.isfile(self.history_path):
            return
        try:
            with open(self.history_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, list):
                self.history = data
        except (OSError, json.JSONDecodeError):
            self.history = []

    # ---------------- saved results
    def save_result(self, df, name="结果"):
        safe = _FILENAME_INVALID.sub("_", str(name)).strip("_") or "结果"
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(self.output_dir, f"{safe}_{stamp}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="结果", index=False)
        return path

    def load_result(self, path):
        return pd.read_excel(path)

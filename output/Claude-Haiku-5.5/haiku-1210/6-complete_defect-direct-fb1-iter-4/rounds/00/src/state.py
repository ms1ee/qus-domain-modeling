"""Application state: datasets, working copy, undo stack, format rules and history."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime

import pandas as pd

from src import data_io
from src import data_processor as dp

DEFAULT_HISTORY_FILE = os.path.join("history", "history.json")
DEFAULT_RESULT_DIR = os.path.join("history", "results")


class AppState:
    """Holds all session state of the interactive tool."""

    def __init__(self, history_file=DEFAULT_HISTORY_FILE, result_dir=DEFAULT_RESULT_DIR):
        self.history_file = history_file
        self.result_dir = result_dir
        self.source_path = None
        self.datasets = {}
        self.current_name = None
        self.work = None
        self.undo_stack = []
        self.format_rules = []
        self.history = self._load_history()

    # ----- data management -------------------------------------------------
    def has_data(self):
        return self.work is not None

    def load_sheets(self, path, sheets):
        if not sheets:
            raise ValueError("没有可导入的工作表")
        self.source_path = path
        self.datasets = dict(sheets)
        self.current_name = next(iter(self.datasets))
        self.work = self.datasets[self.current_name]
        self.undo_stack = []
        self.format_rules = []
        self.add_history("导入数据", f"文件={path}, 工作表={', '.join(self.datasets)}")

    def switch_sheet(self, name):
        if name not in self.datasets:
            raise KeyError(f"工作表 '{name}' 不存在")
        if self.current_name is not None:
            self.datasets[self.current_name] = self.work
        self.current_name = name
        self.work = self.datasets[name]
        self.undo_stack = []
        self.add_history("切换工作表", name)

    def apply(self, new_df, operation, detail=""):
        """Replace the working DataFrame, remembering the previous state for undo."""
        self.undo_stack.append((self.work, list(self.format_rules)))
        self.work = new_df
        self.add_history(operation, detail)

    def apply_rule(self, rule, operation, detail=""):
        """Apply a formatting rule to the working data and keep it for export."""
        new_df = dp.apply_format_rule(self.work, rule)
        self.apply(new_df, operation, detail)
        self.format_rules.append(rule)

    def undo(self):
        if not self.undo_stack:
            return False
        self.work, self.format_rules = self.undo_stack.pop()
        self.add_history("撤销", "恢复上一步操作")
        return True

    # ----- results ----------------------------------------------------------
    def save_result(self, df, name):
        safe = re.sub(r'[\\/:*?"<>|\s]+', "_", name.strip()) or "结果"
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.abspath(os.path.join(self.result_dir, f"{safe}_{stamp}.xlsx"))
        data_io.save_workbook({"结果": df}, path)
        self.add_history("保存结果", name, result_file=path)
        return path

    def load_result(self, path):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"结果文件不存在：{path}")
        return pd.read_excel(path, sheet_name=0)

    # ----- history ----------------------------------------------------------
    def add_history(self, operation, detail="", result_file=None):
        record = {
            "时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": operation,
            "说明": detail,
            "结果文件": result_file or "",
        }
        self.history.append(record)
        self._save_history()

    def _save_history(self):
        try:
            directory = os.path.dirname(os.path.abspath(self.history_file))
            os.makedirs(directory, exist_ok=True)
            with open(self.history_file, "w", encoding="utf-8") as fh:
                json.dump(self.history, fh, ensure_ascii=False, indent=2)
        except OSError as exc:
            print(f"[警告] 历史记录保存失败：{exc}")

    def _load_history(self):
        if not os.path.isfile(self.history_file):
            return []
        try:
            with open(self.history_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

"""Application state: imported workbooks, working data, export format rules and history."""

import json
import os
from datetime import datetime

import pandas as pd

from exporter import export_dataframe, legal_name


class AppState:
    def __init__(self, results_dir: str = "outputs") -> None:
        self.results_dir = results_dir
        self.file_path = None
        self.sheets = {}
        self.active_sheet = None
        self.df = None
        self.format_rules = []
        self.history = []

    def has_data(self) -> bool:
        return self.df is not None

    def load_workbook(self, path: str, sheets: dict) -> None:
        if not sheets:
            raise ValueError("没有可导入的工作表。")
        self.file_path = path
        self.sheets = dict(sheets)
        self.set_active_sheet(next(iter(self.sheets)))

    def set_active_sheet(self, name: str) -> None:
        if name not in self.sheets:
            raise KeyError(f"工作表不存在: {name}")
        self.active_sheet = name
        self.df = self.sheets[name].copy()

    def record(self, operation: str, detail: str = "") -> None:
        self.history.append({
            "时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": operation,
            "详情": detail,
        })

    def save_working_data(self, name: str = "结果") -> str:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(self.results_dir, f"{legal_name(name, 50)}_{stamp}.xlsx")
        export_dataframe(self.df, path)
        self.record("保存结果", path)
        return path

    def list_saved_results(self) -> list:
        if not os.path.isdir(self.results_dir):
            return []
        return sorted(
            os.path.join(self.results_dir, f)
            for f in os.listdir(self.results_dir)
            if f.lower().endswith(".xlsx")
        )

    def load_result(self, path: str) -> None:
        self.df = pd.read_excel(path, engine="openpyxl")
        self.record("加载历史结果", path)

    def history_file(self) -> str:
        return os.path.join(self.results_dir, "history.json")

    def save_history(self, path: str = None) -> str:
        path = path or self.history_file()
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.history, handle, ensure_ascii=False, indent=2)
        return path

    @staticmethod
    def load_history_file(path: str) -> list:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式不正确。")
        return data

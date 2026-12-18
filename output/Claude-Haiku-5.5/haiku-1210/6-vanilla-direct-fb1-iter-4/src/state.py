"""Application state: working datasets, operation history, saved results and format rules."""
import json
import os
from datetime import datetime

import pandas as pd


class AppState:
    """Holds all runtime information shared by the menus."""

    def __init__(self) -> None:
        self.file_path = None
        self.sheet_names = []
        self.datasets = {}          # sheet name -> working DataFrame
        self.current_sheet = None
        self.df = None              # current working DataFrame
        self.format_rules = []      # formatting rules applied during export
        self.history = []           # operation history records
        self.results = {}           # saved named results
        self.preview_rows = 10

    def has_data(self) -> bool:
        return self.df is not None

    def sync_current(self) -> None:
        """Store the current working DataFrame back into the dataset dictionary."""
        if self.current_sheet is not None and self.df is not None:
            self.datasets[self.current_sheet] = self.df

    def set_working_sheet(self, name) -> None:
        if name not in self.datasets:
            raise KeyError(f"工作表 '{name}' 不存在")
        self.current_sheet = name
        self.df = self.datasets[name].copy()

    def switch_sheet(self, name) -> None:
        self.sync_current()
        self.set_working_sheet(name)

    def record(self, operation: str, detail: str, result_name=None) -> dict:
        entry = {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": str(operation),
            "detail": str(detail),
            "result_name": result_name,
        }
        self.history.append(entry)
        return entry

    def save_result(self, name: str, df: pd.DataFrame) -> None:
        self.results[str(name)] = df.copy()

    def save_history(self, path: str) -> None:
        payload = {
            "version": 1,
            "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "records": self.history,
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)

    def load_history(self, path: str) -> int:
        with open(path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
        if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
            raise ValueError("历史记录文件格式不正确")
        records = []
        for item in payload["records"]:
            if not isinstance(item, dict):
                continue
            records.append({
                "time": str(item.get("time", "")),
                "operation": str(item.get("operation", "")),
                "detail": str(item.get("detail", "")),
                "result_name": item.get("result_name"),
            })
        self.history.extend(records)
        return len(records)

    def save_result_file(self, name: str, path: str) -> None:
        if name not in self.results:
            raise KeyError(f"结果 '{name}' 不存在")
        df = self.results[name]
        ext = os.path.splitext(path)[1].lower()
        if ext == ".csv":
            df.to_csv(path, index=False, encoding="utf-8-sig")
        elif ext == ".xlsx":
            df.to_excel(path, index=False, engine="openpyxl")
        else:
            raise ValueError("结果只能保存为 .csv 或 .xlsx 文件")

    def load_result_file(self, path: str, name=None) -> str:
        ext = os.path.splitext(path)[1].lower()
        if ext == ".csv":
            df = pd.read_csv(path, encoding="utf-8-sig")
        elif ext in (".xlsx", ".xls"):
            df = pd.read_excel(path)
        else:
            raise ValueError("仅支持读取 .csv、.xlsx、.xls 文件")
        name = name or os.path.splitext(os.path.basename(path))[0]
        self.results[name] = df
        return name

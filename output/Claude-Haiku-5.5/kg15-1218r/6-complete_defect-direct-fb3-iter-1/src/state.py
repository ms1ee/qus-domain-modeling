"""会话状态、工作数据、结果与操作历史管理。"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
from typing import Optional

import pandas as pd


class SessionState:
    """保存整个交互会话的状态。"""

    def __init__(self) -> None:
        self.source_path: Optional[str] = None
        self.sheets: dict[str, pd.DataFrame] = {}
        self.current_sheet: Optional[str] = None
        self.df: Optional[pd.DataFrame] = None
        self.last_result: Optional[pd.DataFrame] = None
        self.last_result_name: str = ""
        self.format_rules: list[dict] = []
        self.history: list[dict] = []

    # 数据管理 ---------------------------------------------------------
    def has_data(self) -> bool:
        return self.df is not None

    def load_sheets(self, path: str, sheets: dict[str, pd.DataFrame]) -> None:
        if not sheets:
            raise ValueError("没有可加载的工作表")
        self.source_path = path
        self.sheets = dict(sheets)
        self.set_sheet(next(iter(self.sheets)))

    def set_sheet(self, name: str) -> None:
        if name not in self.sheets:
            raise KeyError(f"工作表不存在：{name}")
        self.current_sheet = name
        self.df = self.sheets[name].copy()

    def set_result(self, df: pd.DataFrame, name: str) -> None:
        self.last_result = df
        self.last_result_name = name

    # 历史记录 ---------------------------------------------------------
    def record(self, operation: str, detail: str, result_file: str = "") -> None:
        self.history.append({
            "时间": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": operation,
            "详情": detail,
            "结果文件": result_file,
        })

    def save_history(self, path: str) -> None:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.history, fh, ensure_ascii=False, indent=2)

    def load_history(self, path: str) -> int:
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史记录文件不存在：{path}")
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, list) or not all(isinstance(x, dict) for x in data):
            raise ValueError("历史记录文件格式不正确")
        self.history.extend(data)
        return len(data)

    # 结果保存与加载 ---------------------------------------------------
    def save_result(self, directory: str) -> str:
        if self.last_result is None:
            raise ValueError("当前没有可保存的结果")
        os.makedirs(directory, exist_ok=True)
        name = self.last_result_name or "结果"
        safe_name = re.sub(r'[\\/:*?"<>|]', "_", name)
        timestamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(directory, f"{safe_name}_{timestamp}.xlsx")
        keep_index = not isinstance(self.last_result.index, pd.RangeIndex)
        self.last_result.to_excel(path, index=keep_index, engine="openpyxl")
        self.record("保存结果", name, path)
        return path

    def load_result(self, path: str) -> pd.DataFrame:
        if not os.path.isfile(path):
            raise FileNotFoundError(f"结果文件不存在：{path}")
        df = pd.read_excel(path, engine="openpyxl")
        name = os.path.splitext(os.path.basename(path))[0]
        self.set_result(df, name)
        self.record("加载结果", path, path)
        return df

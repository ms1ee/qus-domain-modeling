"""会话状态管理：工作表数据、格式化规则、操作历史的保存与加载。"""

import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime

import pandas as pd

from data_processor import FormattingRule


@dataclass
class HistoryEntry:
    """单条操作历史记录。"""
    timestamp: str
    operation_type: str
    result_path: str = ""
    sheet_name: str = ""


class AppState:
    """保存整个会话的状态。"""

    def __init__(self, results_dir=None):
        self.results_dir = os.path.abspath(results_dir or os.path.join(os.getcwd(), "results"))
        self.history_file = os.path.join(self.results_dir, "history.json")
        self.file_path = ""
        self.originals = {}      # 工作表名 -> 原始数据
        self.working = {}        # 工作表名 -> 当前处理中的数据
        self.current_sheet = None
        self.rule = FormattingRule()
        self.history = self._load_history()

    # ----- 数据状态 -----
    @property
    def has_data(self):
        return self.current_sheet is not None and self.current_sheet in self.working

    @property
    def data(self):
        return self.working[self.current_sheet]

    def set_data(self, df):
        self.working[self.current_sheet] = df

    def load_sheets(self, file_path, sheets):
        """导入一组工作表，sheets 为 {工作表名: DataFrame}。"""
        self.file_path = file_path
        for name, df in sheets.items():
            self.originals[name] = df.copy()
            self.working[name] = df.copy()
        self.current_sheet = next(iter(sheets))

    def add_working_table(self, name, df):
        """添加一个新的工作表（如加载的历史结果），并设为当前工作表。"""
        self.originals[name] = df.copy()
        self.working[name] = df.copy()
        self.current_sheet = name

    def restore_current(self):
        self.working[self.current_sheet] = self.originals[self.current_sheet].copy()

    # ----- 历史记录 -----
    def record(self, operation_type, result_path=""):
        entry = HistoryEntry(
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation_type=operation_type,
            result_path=result_path or "",
            sheet_name=self.current_sheet or "",
        )
        self.history.append(entry)
        self._save_history()

    def _load_history(self):
        if not os.path.isfile(self.history_file):
            return []
        try:
            with open(self.history_file, "r", encoding="utf-8") as fh:
                items = json.load(fh)
            return [HistoryEntry(**item) for item in items]
        except (OSError, ValueError, TypeError):
            return []

    def _save_history(self):
        os.makedirs(self.results_dir, exist_ok=True)
        with open(self.history_file, "w", encoding="utf-8") as fh:
            json.dump([asdict(e) for e in self.history], fh, ensure_ascii=False, indent=2)

    # ----- 结果保存与加载 -----
    def save_result(self, df, name, fmt):
        """将结果保存到 results 目录，返回文件路径。"""
        if fmt not in ("xlsx", "csv"):
            raise ValueError("保存格式仅支持 xlsx 或 csv。")
        os.makedirs(self.results_dir, exist_ok=True)
        safe_name = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name)).strip("_") or "result"
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(self.results_dir, f"{safe_name}_{stamp}.{fmt}")
        if fmt == "xlsx":
            df.to_excel(path, index=False, engine="openpyxl")
        else:
            df.to_csv(path, index=False, encoding="utf-8-sig")
        return path

    @staticmethod
    def load_table(path):
        """读取历史保存的结果文件（xlsx 或 csv）。"""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"结果文件不存在: {path}")
        ext = os.path.splitext(path)[1].lower()
        if ext == ".csv":
            try:
                return pd.read_csv(path, encoding="utf-8-sig")
            except UnicodeDecodeError:
                return pd.read_csv(path, encoding="gbk")
        if ext in (".xlsx", ".xls"):
            return pd.read_excel(path)
        raise ValueError("仅支持读取 xlsx 或 csv 结果文件。")

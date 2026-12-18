"""应用状态管理：当前数据、操作历史记录、结果的保存与加载。"""
from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Optional

import pandas as pd

from .utils import sanitize_file_name


class AppState:
    """保存程序运行期间的全部状态。"""

    def __init__(self, base_dir: Optional[str] = None):
        self.base_dir = base_dir or os.getcwd()
        self.output_dir = os.path.join(self.base_dir, "output")
        self.results_dir = os.path.join(self.output_dir, "results")
        self.history_file = os.path.join(self.output_dir, "history.json")
        self.workbook_path: Optional[str] = None
        self.sheets: dict = {}
        self.active_sheet: Optional[str] = None
        self.preview_rows: int = 10
        self.format_rules: list = []
        self.history: list = self._load_history()

    # ----- 当前数据 -----
    def has_data(self) -> bool:
        return self.active_sheet is not None and self.active_sheet in self.sheets

    @property
    def current_df(self) -> pd.DataFrame:
        if not self.has_data():
            raise RuntimeError("尚未导入数据，请先执行“数据导入”。")
        return self.sheets[self.active_sheet]

    def set_current_df(self, df: pd.DataFrame, name: Optional[str] = None) -> None:
        if name is not None:
            self.active_sheet = name
        if self.active_sheet is None:
            self.active_sheet = "历史结果"
        self.sheets[self.active_sheet] = df

    # ----- 历史记录 -----
    def _load_history(self) -> list:
        if os.path.isfile(self.history_file):
            try:
                with open(self.history_file, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, list):
                    return data
            except (OSError, json.JSONDecodeError):
                pass
        return []

    def _write_history(self) -> None:
        os.makedirs(self.output_dir, exist_ok=True)
        with open(self.history_file, "w", encoding="utf-8") as fh:
            json.dump(self.history, fh, ensure_ascii=False, indent=2)

    def save_result(self, df: pd.DataFrame, operation: str) -> str:
        """将结果保存为 Excel 文件并返回绝对路径。"""
        os.makedirs(self.results_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(self.results_dir,
                            f"{stamp}_{sanitize_file_name(operation)}.xlsx")
        df.to_excel(path, index=False)
        return os.path.abspath(path)

    def add_history(self, operation: str, detail: str,
                    result: Optional[pd.DataFrame] = None) -> Optional[str]:
        """记录一次操作。若提供结果则保存结果文件，返回结果文件路径。"""
        saved_path = self.save_result(result, operation) if result is not None else None
        self.history.append({
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "sheet": self.active_sheet,
            "detail": detail,
            "result_file": saved_path,
        })
        self._write_history()
        return saved_path

    def show_history(self) -> None:
        if not self.history:
            print("暂无操作历史记录。")
            return
        rows = []
        for idx, entry in enumerate(self.history, 1):
            rows.append({
                "编号": idx,
                "时间": entry.get("time", ""),
                "操作": entry.get("operation", ""),
                "工作表": entry.get("sheet") or "",
                "详情": entry.get("detail", ""),
                "结果文件": entry.get("result_file") or "无",
            })
        with pd.option_context("display.max_colwidth", 60, "display.width", 250):
            print(pd.DataFrame(rows).to_string(index=False))

    def get_history_entry(self, index: int) -> dict:
        if not self.history:
            raise ValueError("暂无操作历史记录。")
        if index < 0 or index >= len(self.history):
            raise ValueError("历史记录编号超出范围。")
        return self.history[index]

    @staticmethod
    def load_result_file(path: str) -> pd.DataFrame:
        """加载已保存的结果文件（.xlsx / .xls / .csv）。"""
        if not path or not os.path.isfile(path):
            raise FileNotFoundError("结果文件不存在或已被移动。")
        if path.lower().endswith(".csv"):
            return pd.read_csv(path)
        return pd.read_excel(path)

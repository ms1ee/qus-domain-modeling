"""会话状态、菜单定义与操作历史管理。"""

import datetime as dt
import json
import os
from dataclasses import asdict, dataclass

import pandas as pd


@dataclass
class MenuItem:
    """菜单项：界面标签与功能代码。"""
    label: str
    function_code: str


MAIN_MENU = [
    MenuItem("数据导入", "IMPORT"),
    MenuItem("数据格式操作", "FORMAT"),
    MenuItem("数据内容清洗", "CLEAN"),
    MenuItem("统计分析", "STATS"),
    MenuItem("数据拆分与导出", "EXPORT"),
]
HISTORY_MENU = MenuItem("历史记录与结果", "HISTORY")
ALL_MENUS = MAIN_MENU + [HISTORY_MENU]


@dataclass
class HistoryEntry:
    """操作历史记录。"""
    timestamp: str
    operation_type: str
    result_path: str


def default_format_config():
    """默认的格式化规则配置（导出时可选择应用）。"""
    return {
        "numeric": None,       # dict: decimal_places / percentage / scientific
        "date_format": None,   # "date" 或 "datetime"（ISO 8601）
        "string": None,        # dict: case / remove_spaces / filter_special
        "mappings": {},        # 字段名 -> {原值: 新值}
    }


class Session:
    """保存运行期间的全部状态：数据、当前工作表、格式化配置与历史记录。"""

    def __init__(self, output_dir="output"):
        self.start_time = dt.datetime.now()
        self.current_menu = "MAIN"
        self.output_dir = output_dir
        self.results_dir = os.path.join(output_dir, "results")
        os.makedirs(self.results_dir, exist_ok=True)
        self.history_file = os.path.join(output_dir, "history.json")
        self.workbook_path = None
        self.original_sheets = {}   # 工作表名 -> 原始数据
        self.sheets = {}            # 工作表名 -> 当前工作数据
        self.current_sheet = None
        self.preview_rows = 10
        self.format_config = default_format_config()
        self.history = self._load_history()

    # ----- 数据状态 -----
    @property
    def current_df(self):
        if self.current_sheet is None:
            return None
        return self.sheets.get(self.current_sheet)

    def set_current_df(self, df):
        if self.current_sheet is None:
            raise ValueError("尚未选择当前工作表。")
        self.sheets[self.current_sheet] = df

    def restore_current_sheet(self):
        if self.current_sheet is None or self.current_sheet not in self.original_sheets:
            raise ValueError("没有可恢复的原始数据。")
        self.sheets[self.current_sheet] = self.original_sheets[self.current_sheet].copy()

    # ----- 历史记录 -----
    def _load_history(self):
        if not os.path.exists(self.history_file):
            return []
        try:
            with open(self.history_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return [HistoryEntry(**item) for item in data]
        except (OSError, ValueError, TypeError):
            return []

    def _save_history(self):
        with open(self.history_file, "w", encoding="utf-8") as fh:
            json.dump([asdict(h) for h in self.history], fh, ensure_ascii=False, indent=2)

    def record_operation(self, operation_type, df):
        """将结果保存为 xlsx 文件并写入历史记录，返回结果文件路径。"""
        now = dt.datetime.now()
        stamp = now.strftime("%Y%m%d_%H%M%S_%f")
        file_name = f"{stamp}_{len(self.history) + 1}.xlsx"
        path = os.path.abspath(os.path.join(self.results_dir, file_name))
        df.to_excel(path, index=False)
        self.history.append(
            HistoryEntry(
                timestamp=now.isoformat(timespec="seconds"),
                operation_type=operation_type,
                result_path=path,
            )
        )
        self._save_history()
        return path

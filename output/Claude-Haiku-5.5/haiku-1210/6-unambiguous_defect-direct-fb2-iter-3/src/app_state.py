"""应用状态管理：当前数据集、导出格式规则与历史记录。"""
import os

import pandas as pd

from history_manager import HistoryManager

DEFAULT_PREVIEW_ROWS = 10
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_DIR = os.path.join(BASE_DIR, "outputs")


class AppState:
    def __init__(self):
        self.source_path = None
        self.datasets = {}      # 工作表名 -> 当前工作数据
        self.original = {}      # 工作表名 -> 原始数据副本
        self.current_sheet = None
        self.preview_rows = DEFAULT_PREVIEW_ROWS
        self.format_rules = {"enum": {}, "numeric": {}, "date": {}, "string": {}}
        self.history = HistoryManager(OUTPUT_DIR)

    @property
    def has_data(self) -> bool:
        return self.current_sheet is not None and self.current_sheet in self.datasets

    @property
    def df(self) -> pd.DataFrame:
        return self.datasets[self.current_sheet]

    @df.setter
    def df(self, value: pd.DataFrame) -> None:
        self.datasets[self.current_sheet] = value

    def load_sheets(self, path: str, datasets: dict) -> None:
        if not datasets:
            raise ValueError("没有可导入的工作表数据。")
        self.source_path = path
        self.datasets = {name: frame.copy() for name, frame in datasets.items()}
        self.original = {name: frame.copy() for name, frame in datasets.items()}
        self.current_sheet = next(iter(self.datasets))

    def add_dataset(self, name: str, df: pd.DataFrame) -> None:
        self.datasets[name] = df.copy()
        self.original[name] = df.copy()
        self.current_sheet = name

    def reset_current(self) -> None:
        if self.current_sheet not in self.original:
            raise KeyError("该工作表没有原始数据副本，无法重置。")
        self.df = self.original[self.current_sheet].copy()

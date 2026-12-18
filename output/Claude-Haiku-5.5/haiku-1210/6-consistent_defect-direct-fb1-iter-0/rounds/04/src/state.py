"""应用状态管理：多数据集、导出格式规则与操作历史记录。"""

import datetime as dt
from dataclasses import dataclass
from typing import Any

import pandas as pd


@dataclass
class HistoryEntry:
    """单条操作历史记录。"""
    entry_id: int
    time: str
    operation: str
    summary: str
    result: Any = None


class AppState:
    """保存程序运行期间的全部状态。"""

    def __init__(self):
        self.datasets = {}          # 数据集名称 -> DataFrame
        self.current_name = None    # 当前数据集名称
        self.format_rules = []      # 导出时应用的格式规则
        self.preview_rows = 10      # 默认预览行数
        self.history = []           # HistoryEntry 列表
        self._next_id = 1

    def current_df(self):
        """返回当前数据集；不存在时返回 None。"""
        if self.current_name is None:
            return None
        return self.datasets.get(self.current_name)

    def set_current_df(self, df: pd.DataFrame):
        """用新的 DataFrame 替换当前数据集。"""
        if self.current_name is None:
            raise RuntimeError("当前没有可用数据集。")
        self.datasets[self.current_name] = df

    def add_dataset(self, name: str, df: pd.DataFrame, activate=True) -> str:
        """添加数据集，名称重复时自动加序号；返回最终名称。"""
        unique = name
        idx = 1
        while unique in self.datasets:
            idx += 1
            unique = f"{name}_{idx}"
        self.datasets[unique] = df
        if activate or self.current_name is None:
            self.current_name = unique
        return unique

    def record(self, operation: str, summary: str, result=None) -> HistoryEntry:
        """追加一条操作历史记录。"""
        entry = HistoryEntry(
            entry_id=self._next_id,
            time=dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation=operation,
            summary=summary,
            result=result,
        )
        self._next_id += 1
        self.history.append(entry)
        return entry

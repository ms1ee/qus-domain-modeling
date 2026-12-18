"""Application state shared by all menus."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

import pandas as pd

from history import HistoryManager


@dataclass
class AppState:
    workbooks: Dict[str, pd.DataFrame] = field(default_factory=dict)
    source_path: Optional[str] = None
    current_sheet: Optional[str] = None
    preview_rows: int = 10
    format_rules: List[dict] = field(default_factory=list)
    history: HistoryManager = field(default_factory=HistoryManager)

    @property
    def has_data(self) -> bool:
        return self.current_sheet is not None and self.current_sheet in self.workbooks

    @property
    def df(self) -> pd.DataFrame:
        if not self.has_data:
            raise ValueError("请先导入数据（菜单 1 数据导入）。")
        return self.workbooks[self.current_sheet]

    def set_df(self, frame: pd.DataFrame) -> None:
        if not self.has_data:
            raise ValueError("请先导入数据（菜单 1 数据导入）。")
        self.workbooks[self.current_sheet] = frame

    def load_workbook(self, path: str, frames: Dict[str, pd.DataFrame]) -> None:
        if not frames:
            raise ValueError("没有导入任何工作表。")
        self.source_path = path
        self.workbooks = dict(frames)
        self.current_sheet = next(iter(self.workbooks))

    def switch_sheet(self, name: str) -> None:
        if name not in self.workbooks:
            raise ValueError(f"工作表不存在: {name}")
        self.current_sheet = name

    def record(self, operation: str, summary: str, data: Optional[pd.DataFrame] = None) -> None:
        self.history.add(operation, summary, data)

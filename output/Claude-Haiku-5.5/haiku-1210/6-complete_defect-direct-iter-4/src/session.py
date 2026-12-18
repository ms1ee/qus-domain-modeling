"""Session state shared by all command-line modules."""
from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd

from data_loader import load_sheets
from history import HistoryManager


class Session:
    """Holds the imported workbook, per-sheet working data, pending format rules and history."""

    def __init__(self) -> None:
        self.history = HistoryManager()
        self.file_path: Optional[str] = None
        self.original: Dict[str, pd.DataFrame] = {}
        self.working_map: Dict[str, pd.DataFrame] = {}
        self.active_sheet: Optional[str] = None
        self.format_rules: List[dict] = []

    @property
    def sheet_names(self) -> List[str]:
        return list(self.original.keys())

    @property
    def working(self) -> Optional[pd.DataFrame]:
        if self.active_sheet is None:
            return None
        return self.working_map.get(self.active_sheet)

    @working.setter
    def working(self, df: pd.DataFrame) -> None:
        if self.active_sheet is None:
            raise RuntimeError("尚未选择工作表")
        self.working_map[self.active_sheet] = df

    @property
    def has_data(self) -> bool:
        return self.working is not None

    def load_file(self, path: str, sheet_names: List[str]) -> None:
        data = load_sheets(path, sheet_names)
        self.file_path = path
        self.original = data
        self.working_map = {name: df.copy() for name, df in data.items()}
        self.active_sheet = sheet_names[0]
        self.format_rules = []

    def switch_sheet(self, name: str) -> None:
        if name not in self.original:
            raise ValueError(f"工作表 '{name}' 不存在")
        self.active_sheet = name

    def reset_active_sheet(self) -> None:
        if self.active_sheet is None:
            raise RuntimeError("尚未选择工作表")
        self.working_map[self.active_sheet] = self.original[self.active_sheet].copy()
        self.format_rules = []

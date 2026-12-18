"""Application session state shared by all menus."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

import pandas as pd

from formatting import FormattingRule
from history import OperationHistory


@dataclass
class Session:
    output_dir: str
    history: OperationHistory
    preview_rows: int = 10
    file_path: Optional[str] = None
    sheet_names: List[str] = field(default_factory=list)
    datasets: Dict[str, pd.DataFrame] = field(default_factory=dict)
    current_sheet: Optional[str] = None
    formatting_rule: Optional[FormattingRule] = None

    def has_data(self) -> bool:
        return self.current_sheet is not None and self.current_sheet in self.datasets

    def require_df(self) -> pd.DataFrame:
        if not self.has_data():
            raise ValueError("请先导入数据（主菜单 1 数据导入）。")
        return self.datasets[self.current_sheet]

    def set_current_df(self, df: pd.DataFrame) -> None:
        if self.current_sheet is None:
            self.current_sheet = "结果"
        self.datasets[self.current_sheet] = df

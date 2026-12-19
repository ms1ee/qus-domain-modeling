"""应用运行状态：当前工作簿、当前工作数据、格式化规则与操作历史。"""

from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from . import data_import
from .data_import import Workbook
from .formatting import FormattingRule
from .history import OperationHistory


@dataclass
class AppState:
    workbook: Optional[Workbook] = None
    current_sheet: Optional[str] = None
    working_df: Optional[pd.DataFrame] = None
    formatting_rule: FormattingRule = field(default_factory=FormattingRule)
    history: OperationHistory = field(default_factory=OperationHistory)
    output_dir: str = "output"
    preview_rows: int = 10

    def require_data(self) -> pd.DataFrame:
        if self.working_df is None:
            raise ValueError("当前没有可用数据，请先在【数据导入】中导入Excel文件。")
        return self.working_df

    def select_sheet(self, name: str) -> None:
        if self.workbook is None:
            raise ValueError("请先导入Excel文件。")
        if name not in self.workbook.sheet_names:
            raise ValueError(f"工作表不存在：{name}")
        if name not in self.workbook.sheets:
            data_import.load_sheets(self.workbook, [name])
        self.current_sheet = name
        self.working_df = self.workbook.sheets[name].copy()

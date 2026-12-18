"""Shared application state for the interactive session."""
import os
from typing import Dict, List, Optional

import pandas as pd

from data_processor import FormattingRule, TransformationConfig
from history import OperationHistory
from models import Workbook, Worksheet

DEFAULT_OUTPUT_DIR_NAME = "output"


class AppState:
    def __init__(self, output_dir: Optional[str] = None) -> None:
        self.output_dir = os.path.abspath(output_dir or os.path.join(os.getcwd(), DEFAULT_OUTPUT_DIR_NAME))
        self.workbook: Optional[Workbook] = None
        self.worksheets: List[Worksheet] = []
        self.datasets: Dict[str, pd.DataFrame] = {}
        self.current_name: Optional[str] = None
        self.formatting_rule = FormattingRule()
        self.transform_config = TransformationConfig()
        self.preview_rows = 5
        self.history = OperationHistory()

    @property
    def current_df(self) -> Optional[pd.DataFrame]:
        if self.current_name is None:
            return None
        return self.datasets.get(self.current_name)

    def add_dataset(self, name: str, df: pd.DataFrame) -> str:
        key = name
        index = 1
        while key in self.datasets:
            index += 1
            key = f"{name}_{index}"
        self.datasets[key] = df.reset_index(drop=True)
        return key

    def set_current(self, name: str) -> None:
        if name not in self.datasets:
            raise KeyError(f"数据集“{name}”不存在。")
        self.current_name = name

    def replace_current(self, df: pd.DataFrame) -> None:
        if self.current_name is None:
            raise ValueError("当前没有可用数据集。")
        self.datasets[self.current_name] = df.reset_index(drop=True)

    def ensure_output_dir(self) -> str:
        os.makedirs(self.output_dir, exist_ok=True)
        return self.output_dir

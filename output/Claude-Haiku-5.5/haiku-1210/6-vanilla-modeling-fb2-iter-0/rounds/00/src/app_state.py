"""应用会话状态：会话信息、已导入的工作簿与数据集、当前工作数据。"""
import os
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Optional

import pandas as pd

from history import HistoryManager


@dataclass
class Session:
    sessionId: str
    startTime: datetime
    currentMenu: str = "主菜单"


class AppState:
    def __init__(self, base_dir: Optional[str] = None):
        self.session = Session(uuid.uuid4().hex, datetime.now(), "主菜单")
        self.output_dir = os.path.join(base_dir or os.getcwd(), "outputs")
        self.history = HistoryManager(self.output_dir)
        self.workbook = None
        self.datasets: Dict[str, pd.DataFrame] = {}   # 原始导入的工作表数据
        self.working_name: Optional[str] = None       # 当前工作数据集名称
        self.working_df: Optional[pd.DataFrame] = None  # 当前工作数据（经过操作后的结果）
        self.last_result: Optional[str] = None        # 最近一次分析结果文本

    def select_dataset(self, name: str) -> None:
        self.working_name = name
        self.working_df = self.datasets[name].copy()

    def update_working(self, df: pd.DataFrame) -> None:
        self.working_df = df.reset_index(drop=True)

    def reset_working(self) -> None:
        if self.working_name is not None:
            self.working_df = self.datasets[self.working_name].copy()

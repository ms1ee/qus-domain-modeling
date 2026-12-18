"""Application state: working dataset, loaded worksheets and operation history."""
import datetime as dt
from dataclasses import dataclass
from typing import Any


@dataclass
class HistoryRecord:
    index: int
    time: str
    operation: str
    detail: str
    result: Any


class AppState:
    """Holds the current working DataFrame, loaded sheets, export rules and history."""

    def __init__(self):
        self.df = None
        self.source_path = None
        self.sheet_name = None
        self.loaded_sheets = {}
        self.history = []
        self.export_rules = {"decimals": None, "date_format": None}

    def require_data(self):
        if self.df is None:
            raise ValueError("尚未导入数据，请先在“数据导入”中导入Excel文件。")
        return self.df

    def set_loaded_sheets(self, path, frames):
        if not frames:
            raise ValueError("未读取到任何工作表。")
        self.source_path = path
        self.loaded_sheets = dict(frames)
        self.sheet_name = next(iter(self.loaded_sheets))
        self.df = self.loaded_sheets[self.sheet_name]

    def switch_sheet(self, name):
        if name not in self.loaded_sheets:
            raise ValueError(f"工作表 '{name}' 不存在。")
        self.sheet_name = name
        self.df = self.loaded_sheets[name]

    def add_history(self, operation, detail, result):
        record = HistoryRecord(
            index=len(self.history) + 1,
            time=dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation=operation,
            detail=detail,
            result=result,
        )
        self.history.append(record)
        return record

    def get_history(self, index):
        if not 1 <= index <= len(self.history):
            raise ValueError("历史记录编号不存在。")
        return self.history[index - 1]

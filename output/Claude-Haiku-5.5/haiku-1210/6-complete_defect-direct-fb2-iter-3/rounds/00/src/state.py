"""Session state: loaded workbook, working data, formatting rules and history."""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import pandas as pd

from .exporter import write_workbook


@dataclass
class HistoryEntry:
    id: int
    time: str
    operation: str
    summary: str
    result: Optional[pd.DataFrame] = None


def _text(value):
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return ""
    return str(value)


class Session:
    """Holds all state shared between menu operations."""

    INDEX_SHEET = "索引"

    def __init__(self):
        self.file_path = None
        self.workbook = {}
        self.current_sheet = None
        self.original_df = None
        self.working_df = None
        self.format_rules = []
        self.preview_rows = 5
        self.history = []
        self._next_id = 1

    # ------------------------------------------------------------ data state
    def load_workbook(self, path, workbook, working_df, current_sheet):
        self.file_path = path
        self.workbook = dict(workbook)
        self.current_sheet = current_sheet
        self.original_df = working_df.reset_index(drop=True)
        self.working_df = self.original_df.copy()

    def switch_sheet(self, name):
        if name not in self.workbook:
            raise KeyError(f"工作表不存在：{name}")
        self.current_sheet = name
        self.original_df = self.workbook[name].reset_index(drop=True)
        self.working_df = self.original_df.copy()

    def reset_working(self):
        if self.original_df is None:
            raise ValueError("尚未导入数据。")
        self.working_df = self.original_df.copy()

    def set_working(self, df):
        self.working_df = df.reset_index(drop=True)

    def has_data(self):
        return self.working_df is not None

    # --------------------------------------------------------------- history
    def add_history(self, operation, summary, result=None):
        entry = HistoryEntry(
            id=self._next_id,
            time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation=operation,
            summary=summary,
            result=None if result is None else result.copy(),
        )
        self._next_id += 1
        self.history.append(entry)
        return entry

    def find_history(self, entry_id):
        for entry in self.history:
            if entry.id == entry_id:
                return entry
        return None

    def save_history(self, path):
        if not self.history:
            raise ValueError("暂无历史记录可保存。")
        index_rows = []
        result_sheets = {}
        for entry in self.history:
            result_name = ""
            if entry.result is not None:
                result_name = f"R{entry.id}"
                result_sheets[result_name] = entry.result
            index_rows.append({
                "编号": entry.id,
                "时间": entry.time,
                "操作": entry.operation,
                "摘要": entry.summary,
                "结果表": result_name,
            })
        sheets = {self.INDEX_SHEET: pd.DataFrame(index_rows)}
        sheets.update(result_sheets)
        write_workbook(sheets, path)
        return path

    def load_history(self, path):
        try:
            sheets = pd.read_excel(path, sheet_name=None)
        except Exception as exc:
            raise ValueError(f"无法读取历史记录文件：{exc}")
        if self.INDEX_SHEET not in sheets:
            raise ValueError("该文件不是有效的历史记录文件（缺少“索引”工作表）。")

        loaded = 0
        for _, row in sheets[self.INDEX_SHEET].iterrows():
            result_name = _text(row.get("结果表"))
            result = None
            if result_name and result_name in sheets:
                result = sheets[result_name]
            self.history.append(HistoryEntry(
                id=self._next_id,
                time=_text(row.get("时间")),
                operation=_text(row.get("操作")),
                summary=_text(row.get("摘要")),
                result=result,
            ))
            self._next_id += 1
            loaded += 1
        return loaded
</antml>

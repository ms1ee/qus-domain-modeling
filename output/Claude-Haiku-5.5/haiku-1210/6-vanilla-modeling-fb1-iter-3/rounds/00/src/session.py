"""会话状态管理：导入的工作簿、当前结果、操作历史的保存与加载。"""
from __future__ import annotations

import json
import os
import uuid
from dataclasses import asdict
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd

from src.models import HistoryEntry, Workbook

DEFAULT_PREVIEW_ROWS = 10
DEFAULT_OUTPUT_DIR = "output"


class OperationHistory:
    """操作历史记录：添加、保存为 JSON、从 JSON 加载。"""

    def __init__(self) -> None:
        self.entries: List[HistoryEntry] = []
        self.saved_path: Optional[str] = None

    def add(self, operation_type: str, summary: str) -> HistoryEntry:
        entry = HistoryEntry(
            timestamp=datetime.now().isoformat(timespec="seconds"),
            operation_type=operation_type,
            summary=summary,
        )
        self.entries.append(entry)
        return entry

    def save(self, path: str) -> str:
        abs_path = os.path.abspath(path)
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        with open(abs_path, "w", encoding="utf-8") as handle:
            json.dump([asdict(entry) for entry in self.entries], handle,
                      ensure_ascii=False, indent=2)
        self.saved_path = abs_path
        return abs_path

    @staticmethod
    def load_entries(path: str) -> List[HistoryEntry]:
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史记录文件不存在：{path}")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                raw = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError("历史记录文件不是有效的 JSON 格式。") from exc
        if not isinstance(raw, list):
            raise ValueError("历史记录文件格式不正确。")
        entries: List[HistoryEntry] = []
        for item in raw:
            if not isinstance(item, dict) or not all(
                    k in item for k in ("timestamp", "operation_type", "summary")):
                raise ValueError("历史记录条目缺少必要字段。")
            entries.append(HistoryEntry(
                timestamp=str(item["timestamp"]),
                operation_type=str(item["operation_type"]),
                summary=str(item["summary"]),
            ))
        return entries


class Session:
    """一次命令行会话的全部状态。"""

    def __init__(self, preview_row_count: int = DEFAULT_PREVIEW_ROWS,
                 output_dir: str = DEFAULT_OUTPUT_DIR) -> None:
        self.session_id: str = uuid.uuid4().hex[:8]
        self.start_time: datetime = datetime.now()
        self.preview_row_count: int = preview_row_count
        self.output_dir: str = os.path.abspath(output_dir)
        self.workbook: Optional[Workbook] = None
        self.sheets: Dict[str, pd.DataFrame] = {}
        self.current_sheet: Optional[str] = None
        self.history: OperationHistory = OperationHistory()

    @property
    def has_data(self) -> bool:
        return self.current_sheet is not None and self.current_sheet in self.sheets

    @property
    def current_df(self) -> pd.DataFrame:
        return self.sheets[self.current_sheet]

    def load_workbook(self, path: str, all_sheet_names: List[str],
                      loaded_sheets: Dict[str, pd.DataFrame]) -> None:
        ext = os.path.splitext(path)[1].lower().lstrip(".")
        self.workbook = Workbook(
            file_path=os.path.abspath(path),
            format=ext,
            sheet_count=len(all_sheet_names),
        )
        self.sheets = dict(loaded_sheets)
        self.current_sheet = next(iter(self.sheets)) if self.sheets else None
        self.history.add("数据导入",
                         f"导入文件 {os.path.basename(path)}，工作表：{', '.join(self.sheets)}")

    def select_sheet(self, name: str) -> None:
        if name not in self.sheets:
            raise ValueError(f"工作表不存在：{name}")
        self.current_sheet = name

    def set_current_df(self, df: pd.DataFrame, operation_type: str, summary: str) -> None:
        if not self.has_data:
            raise ValueError("当前没有可用的数据。")
        self.sheets[self.current_sheet] = df
        self.history.add(operation_type, summary)

    def record(self, operation_type: str, summary: str) -> None:
        self.history.add(operation_type, summary)

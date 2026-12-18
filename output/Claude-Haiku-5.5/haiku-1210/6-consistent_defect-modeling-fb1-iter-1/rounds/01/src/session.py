"""会话状态与操作历史管理。"""

from __future__ import annotations

import datetime as dt
import os
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

import pandas as pd

from .data_io import load_json, save_json
from .data_processor import FormattingRule

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass
class HistoryEntry:
    timestamp: str
    operation_type: str
    description: str
    result_path: Optional[str] = None


@dataclass
class AnalysisResult:
    result_type: str
    saved_file_path: str
    created_at: str


class OperationHistory:
    """操作历史记录，支持最大条数限制、保存与加载。"""

    def __init__(self, max_entries: int = 200) -> None:
        if max_entries < 1:
            raise ValueError("历史记录上限必须大于0。")
        self.max_entries = max_entries
        self._entries: List[HistoryEntry] = []

    def add(self, operation_type: str, description: str, result_path: Optional[str] = None) -> HistoryEntry:
        entry = HistoryEntry(
            timestamp=dt.datetime.now().strftime(TIME_FORMAT),
            operation_type=operation_type,
            description=description,
            result_path=result_path,
        )
        self._entries.append(entry)
        if len(self._entries) > self.max_entries:
            del self._entries[: len(self._entries) - self.max_entries]
        return entry

    def entries(self) -> List[HistoryEntry]:
        return list(self._entries)

    def __len__(self) -> int:
        return len(self._entries)

    def save(self, path: str) -> str:
        payload = {
            "maxEntries": self.max_entries,
            "entries": [asdict(entry) for entry in self._entries],
        }
        return save_json(payload, path)

    def load(self, path: str) -> int:
        data = load_json(path)
        raw_entries = data.get("entries") if isinstance(data, dict) else None
        if not isinstance(raw_entries, list):
            raise ValueError("历史记录文件格式不正确。")
        entries: List[HistoryEntry] = []
        for item in raw_entries:
            if not isinstance(item, dict) or "operation_type" not in item:
                raise ValueError("历史记录文件中的记录格式不正确。")
            entries.append(
                HistoryEntry(
                    timestamp=str(item.get("timestamp", "")),
                    operation_type=str(item.get("operation_type", "")),
                    description=str(item.get("description", "")),
                    result_path=item.get("result_path"),
                )
            )
        self._entries = entries[-self.max_entries:]
        return len(self._entries)


class Session:
    """当前会话状态：已加载的工作簿、工作表数据、格式化规则与历史记录。"""

    def __init__(self, output_dir: str = "output") -> None:
        self.start_time = dt.datetime.now()
        self.current_menu = "main"
        self.workbook_path: Optional[str] = None
        self.file_format: Optional[str] = None
        self.sheet_names: List[str] = []
        self.datasets: Dict[str, pd.DataFrame] = {}
        self.active_sheet: Optional[str] = None
        self.formatting_rule = FormattingRule()
        self.history = OperationHistory()
        self.results: List[AnalysisResult] = []
        self.output_dir = output_dir

    @property
    def has_data(self) -> bool:
        return bool(self.datasets) and self.active_sheet in self.datasets

    @property
    def working_df(self) -> pd.DataFrame:
        if not self.has_data:
            raise ValueError("请先在【数据导入】中导入数据。")
        return self.datasets[self.active_sheet]

    def set_working_df(self, df: pd.DataFrame) -> None:
        self.datasets[self.active_sheet] = df

    def output_path(self, filename: str) -> str:
        return os.path.join(self.output_dir, filename)

    def record_result(self, result_type: str, path: str, description: str) -> None:
        self.results.append(
            AnalysisResult(
                result_type=result_type,
                saved_file_path=path,
                created_at=dt.datetime.now().strftime(TIME_FORMAT),
            )
        )
        self.history.add(result_type, description, path)

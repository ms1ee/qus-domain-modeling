"""应用状态管理：数据集、当前工作数据、格式化规则与操作历史。"""
from __future__ import annotations

import pickle
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from . import config

HISTORY_FORMAT = "eda-history"


@dataclass
class HistoryEntry:
    """单条操作历史记录。"""

    entry_id: int
    timestamp: str
    operation: str
    summary: str
    result: Any = None


class AppState:
    """保存程序运行期间的所有状态。"""

    def __init__(self) -> None:
        self.datasets: dict[str, pd.DataFrame] = {}
        self.active_name: str | None = None
        self.source_path: str | None = None
        self.format_rules: list[dict[str, Any]] = []
        self.history: list[HistoryEntry] = []
        self._next_id = 1

    @property
    def current(self) -> pd.DataFrame | None:
        if self.active_name is None:
            return None
        return self.datasets.get(self.active_name)

    def add_datasets(self, datasets: dict[str, pd.DataFrame], source_path: str) -> None:
        if not datasets:
            raise ValueError("没有导入任何工作表。")
        self.datasets = dict(datasets)
        self.active_name = next(iter(self.datasets))
        self.source_path = str(source_path)
        self.format_rules = []

    def select_sheet(self, name: str) -> None:
        if name not in self.datasets:
            raise ValueError(f"工作表“{name}”不存在。")
        self.active_name = name

    def set_current(self, df: pd.DataFrame) -> None:
        if self.active_name is None:
            self.active_name = "当前数据"
        self.datasets[self.active_name] = df

    def record(self, operation: str, summary: str, result: Any = None) -> HistoryEntry:
        entry = HistoryEntry(
            entry_id=self._next_id,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation=operation,
            summary=summary,
            result=result,
        )
        self._next_id += 1
        self.history.append(entry)
        return entry

    def get_entry(self, entry_id: int) -> HistoryEntry:
        for entry in self.history:
            if entry.entry_id == entry_id:
                return entry
        raise ValueError(f"不存在编号为 {entry_id} 的历史记录。")

    def save_history(self, path: str | Path = config.HISTORY_FILE) -> Path:
        target = Path(path)
        if target.parent and not target.parent.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
        payload = {"format": HISTORY_FORMAT, "version": 1, "entries": self.history}
        with open(target, "wb") as fh:
            pickle.dump(payload, fh)
        return target

    def load_history(self, path: str | Path, replace: bool = True) -> int:
        """加载历史文件。注意：历史文件由本程序生成，请勿加载来源不明的文件。"""
        target = Path(path)
        if not target.is_file():
            raise ValueError(f"历史记录文件不存在：{target}")
        with open(target, "rb") as fh:
            payload = pickle.load(fh)
        if not isinstance(payload, dict) or payload.get("format") != HISTORY_FORMAT:
            raise ValueError("文件不是有效的历史记录文件。")
        entries = list(payload.get("entries", []))
        if replace:
            self.history = []
            self._next_id = 1
        for entry in entries:
            entry.entry_id = self._next_id
            self._next_id += 1
            self.history.append(entry)
        return len(entries)

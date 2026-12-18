"""Application state: loaded workbooks, working copies, history and export rules."""

from __future__ import annotations

import datetime as dt
import json
import os
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

FormatRule = Tuple[str, Callable[[pd.DataFrame], pd.DataFrame]]


@dataclass
class HistoryEntry:
    entry_id: int
    created_at: str
    operation: str
    result: Any


def _now() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _copy_result(result: Any) -> Any:
    if isinstance(result, pd.DataFrame):
        return result.copy()
    if isinstance(result, dict):
        return dict(result)
    return result


def _jsonable(value: Any) -> Any:
    """Convert nested results into JSON-serialisable structures."""
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not np.isfinite(value):
        return None
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


class HistoryManager:
    """Keeps operation results in memory and supports saving and loading them."""

    def __init__(self) -> None:
        self._entries: List[HistoryEntry] = []
        self._next_id = 1

    def add(self, operation: str, result: Any) -> HistoryEntry:
        entry = HistoryEntry(self._next_id, _now(), operation, _copy_result(result))
        self._entries.append(entry)
        self._next_id += 1
        return entry

    def entries(self) -> List[HistoryEntry]:
        return list(self._entries)

    def get(self, entry_id: int) -> HistoryEntry:
        for entry in self._entries:
            if entry.entry_id == entry_id:
                return entry
        raise KeyError(f"不存在编号为 {entry_id} 的历史记录。")

    def save(self, entry_id: int, directory: str) -> str:
        entry = self.get(entry_id)
        os.makedirs(directory, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        base = f"history_{entry.entry_id}_{stamp}"
        result = entry.result
        if isinstance(result, pd.DataFrame):
            path = os.path.join(directory, base + ".csv")
            result.to_csv(path, index=False, encoding="utf-8-sig")
        elif isinstance(result, dict):
            path = os.path.join(directory, base + ".json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(_jsonable(result), handle, ensure_ascii=False, indent=2)
        else:
            path = os.path.join(directory, base + ".txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(str(result))
        return path

    def load(self, path: str) -> HistoryEntry:
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        ext = os.path.splitext(path)[1].lower()
        if ext == ".csv":
            result: Any = pd.read_csv(path, encoding="utf-8-sig")
        elif ext == ".json":
            with open(path, "r", encoding="utf-8") as handle:
                result = json.load(handle)
        elif ext == ".txt":
            with open(path, "r", encoding="utf-8") as handle:
                result = handle.read()
        else:
            raise ValueError("仅支持加载 .csv、.json 或 .txt 格式的结果文件。")
        return self.add(f"加载结果文件: {os.path.basename(path)}", result)


class AppState:
    """Holds the whole working session."""

    def __init__(self) -> None:
        self.source_path: Optional[str] = None
        self.sheets: Dict[str, pd.DataFrame] = {}
        self.working: Dict[str, pd.DataFrame] = {}
        self.current_sheet: Optional[str] = None
        self.history = HistoryManager()
        self.format_rules: List[FormatRule] = []
        self.output_dir = "outputs"

    def load_sheets(self, path: str, sheets: Dict[str, pd.DataFrame]) -> None:
        if not sheets:
            raise ValueError("没有可导入的工作表。")
        self.source_path = path
        self.sheets = {name: df.copy() for name, df in sheets.items()}
        self.working = {name: df.copy() for name, df in sheets.items()}
        self.current_sheet = next(iter(sheets))

    def sheet_names(self) -> List[str]:
        return list(self.sheets)

    def set_current_sheet(self, name: str) -> None:
        if name not in self.working:
            raise KeyError(f"工作表不存在：{name}")
        self.current_sheet = name

    @property
    def current_df(self) -> Optional[pd.DataFrame]:
        if self.current_sheet is None:
            return None
        return self.working.get(self.current_sheet)

    def require_data(self) -> pd.DataFrame:
        df = self.current_df
        if df is None:
            raise ValueError("尚未导入数据，请先执行「数据导入」。")
        return df

    def commit(self, operation: str, df: pd.DataFrame, record: bool = True) -> None:
        """Replace the working dataset of the current sheet and log the operation."""
        if self.current_sheet is None:
            raise ValueError("尚未导入数据，请先执行「数据导入」。")
        self.working[self.current_sheet] = df
        if record:
            self.history.add(operation, df)

    def record(self, operation: str, result: Any):
        return self.history.add(operation, result)

    def add_format_rule(self, description: str, func: Callable[[pd.DataFrame], pd.DataFrame]) -> None:
        self.format_rules.append((description, func))

    def build_formatter(self) -> Optional[Callable[[pd.DataFrame], pd.DataFrame]]:
        """Combine all configured formatting rules into one function (or None)."""
        if not self.format_rules:
            return None
        rules = list(self.format_rules)

        def apply(df: pd.DataFrame) -> pd.DataFrame:
            result = df
            for _, func in rules:
                result = func(result)
            return result

        return apply

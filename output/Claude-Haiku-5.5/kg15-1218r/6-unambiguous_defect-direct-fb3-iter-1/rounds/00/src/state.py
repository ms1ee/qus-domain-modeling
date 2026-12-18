"""Application state: current data, formatting rules and operation history."""

from __future__ import annotations

import datetime as dt
import json
import os
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

import numpy as np
import pandas as pd


@dataclass
class HistoryEntry:
    index: int
    timestamp: str
    operation: str
    summary: str
    result: Any = None


@dataclass
class FormatRule:
    description: str
    columns: List[str]
    func: Callable[[pd.DataFrame], pd.DataFrame]


def to_jsonable(obj: Any) -> Any:
    """Convert nested results (DataFrames, numpy values, dicts) into JSON-friendly objects."""
    if isinstance(obj, pd.DataFrame):
        return obj.to_dict(orient="records")
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, np.generic):
        return obj.item()
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, (pd.Timestamp, dt.datetime, dt.date)):
        return str(obj)
    return str(obj)


class AppState:
    """Holds imported datasets, the active dataset, format rules and history."""

    def __init__(self) -> None:
        self.workbook_path: Optional[str] = None
        self.datasets: Dict[str, pd.DataFrame] = {}
        self.active_sheet: Optional[str] = None
        self.current_df: Optional[pd.DataFrame] = None
        self.format_rules: List[FormatRule] = []
        self.history: List[HistoryEntry] = []

    # ----- data management -----
    def has_data(self) -> bool:
        return self.current_df is not None

    def load_datasets(self, path: str, frames: Dict[str, pd.DataFrame]) -> None:
        if not frames:
            raise ValueError("没有可导入的工作表数据。")
        self.workbook_path = path
        self.datasets = dict(frames)
        first = next(iter(self.datasets))
        self.active_sheet = first
        self.current_df = self.datasets[first]

    def set_current(self, df: pd.DataFrame) -> None:
        self.current_df = df
        if self.active_sheet is not None:
            self.datasets[self.active_sheet] = df

    def switch_sheet(self, name: str) -> None:
        if name not in self.datasets:
            raise ValueError(f"工作表 '{name}' 不存在。")
        self.active_sheet = name
        self.current_df = self.datasets[name]

    # ----- formatting rules -----
    def add_format_rule(self, description: str, columns: List[str],
                        func: Callable[[pd.DataFrame], pd.DataFrame]) -> None:
        self.format_rules.append(FormatRule(description, list(columns), func))

    def list_format_rules(self) -> List[str]:
        return [rule.description for rule in self.format_rules]

    def build_formatter(self) -> Optional[Callable[[pd.DataFrame], pd.DataFrame]]:
        """Return a function applying all configured rules (skipping rules whose columns are missing)."""
        rules = list(self.format_rules)
        if not rules:
            return None

        def apply(df: pd.DataFrame) -> pd.DataFrame:
            result = df
            for rule in rules:
                if all(col in result.columns for col in rule.columns):
                    result = rule.func(result)
            return result

        return apply

    # ----- history -----
    def add_history(self, operation: str, summary: str, result: Any = None) -> HistoryEntry:
        entry = HistoryEntry(
            index=len(self.history) + 1,
            timestamp=dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation=operation,
            summary=summary,
            result=result,
        )
        self.history.append(entry)
        return entry

    def get_history_entry(self, index: int) -> HistoryEntry:
        if not 1 <= index <= len(self.history):
            raise ValueError("历史记录编号无效。")
        return self.history[index - 1]

    def save_history_result(self, index: int, directory: str) -> str:
        entry = self.get_history_entry(index)
        if entry.result is None:
            raise ValueError("该历史记录没有可保存的结果。")
        os.makedirs(directory, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        base = f"history_{index}_{stamp}"
        if isinstance(entry.result, pd.DataFrame):
            path = os.path.join(directory, base + ".csv")
            entry.result.to_csv(path, index=False, encoding="utf-8-sig")
        else:
            path = os.path.join(directory, base + ".json")
            payload = {
                "operation": entry.operation,
                "summary": entry.summary,
                "timestamp": entry.timestamp,
                "result": to_jsonable(entry.result),
            }
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
        return path

    def load_history_result(self, path: str) -> HistoryEntry:
        path = os.path.expanduser(path.strip().strip('"'))
        if not os.path.isfile(path):
            raise ValueError(f"历史结果文件不存在：{path}")
        ext = os.path.splitext(path)[1].lower()
        if ext == ".csv":
            result = pd.read_csv(path, encoding="utf-8-sig")
        elif ext == ".json":
            with open(path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
            result = payload.get("result") if isinstance(payload, dict) else payload
        else:
            raise ValueError("仅支持 .csv 或 .json 格式的历史结果文件。")
        return self.add_history("加载历史结果", f"从 {os.path.basename(path)} 加载", result)

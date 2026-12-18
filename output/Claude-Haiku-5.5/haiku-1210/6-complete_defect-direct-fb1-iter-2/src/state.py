"""Application state: imported datasets, export format rules and operation history."""

import datetime as _dt
import os
import pickle
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import pandas as pd


@dataclass
class HistoryEntry:
    entry_id: int
    time: str
    operation: str
    summary: str
    result: Any = None


class AppState:
    """Holds all session data: datasets, current dataset, rules and history."""

    def __init__(self) -> None:
        self.file_path: Optional[str] = None
        self.datasets: Dict[str, pd.DataFrame] = {}
        self.current_name: Optional[str] = None
        self.history: List[HistoryEntry] = []
        self._next_id = 1
        self.format_rules: Dict[str, Dict[str, Any]] = {
            "enum": {}, "number": {}, "date": {}, "string": {},
        }

    # ---- datasets
    def load_datasets(self, path: str, datasets: Dict[str, pd.DataFrame]) -> None:
        self.file_path = path
        self.datasets.update(datasets)
        if datasets:
            self.current_name = next(iter(datasets))

    def has_data(self) -> bool:
        return self.current_name is not None and self.current_name in self.datasets

    def current_df(self) -> pd.DataFrame:
        if not self.has_data():
            raise ValueError("当前没有可用数据，请先在“数据导入”中导入 Excel 文件。")
        return self.datasets[self.current_name]

    def set_current_df(self, df: pd.DataFrame) -> None:
        if not self.has_data():
            raise ValueError("当前没有可用数据，请先导入数据。")
        self.datasets[self.current_name] = df

    def dataset_names(self) -> List[str]:
        return list(self.datasets.keys())

    def switch_dataset(self, name: str) -> None:
        if name not in self.datasets:
            raise ValueError(f"工作表 '{name}' 不存在。")
        self.current_name = name

    # ---- export rules
    def has_format_rules(self) -> bool:
        return any(self.format_rules.values())

    # ---- history
    def add_history(self, operation: str, summary: str, result: Any = None) -> HistoryEntry:
        entry = HistoryEntry(
            entry_id=self._next_id,
            time=_dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation=operation,
            summary=summary,
            result=result,
        )
        self._next_id += 1
        self.history.append(entry)
        return entry

    def get_history(self, entry_id: int) -> HistoryEntry:
        for entry in self.history:
            if entry.entry_id == entry_id:
                return entry
        raise ValueError(f"不存在编号为 {entry_id} 的历史记录。")

    def save_history_entry(self, entry_id: int, directory: str) -> str:
        """Save a history entry (including its result) to a pickle file."""
        entry = self.get_history(entry_id)
        os.makedirs(directory, exist_ok=True)
        safe_op = re.sub(r'[\\/:*?"<>|\s]+', "_", entry.operation)
        stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(directory, f"history_{entry.entry_id}_{safe_op}_{stamp}.pkl")
        payload = {
            "entry_id": entry.entry_id,
            "time": entry.time,
            "operation": entry.operation,
            "summary": entry.summary,
            "result": entry.result,
        }
        with open(path, "wb") as fh:
            pickle.dump(payload, fh)
        return path

    def load_history_file(self, path: str) -> HistoryEntry:
        """Load a saved history result file and append it to the history list."""
        if not path or not os.path.isfile(path):
            raise ValueError("历史结果文件不存在，请检查路径。")
        try:
            with open(path, "rb") as fh:
                payload = pickle.load(fh)
        except Exception as exc:
            raise ValueError(f"无法读取历史结果文件：{exc}") from exc
        if not isinstance(payload, dict) or "operation" not in payload:
            raise ValueError("历史结果文件格式不正确。")
        return self.add_history(
            f"加载历史[{payload.get('operation')}]",
            f"来自文件 {os.path.basename(path)}：{payload.get('summary', '')}",
            payload.get("result"),
        )

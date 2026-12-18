"""Session state, operation history, and saving/loading of analysis results."""

import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd

from src.data_processor import FormattingRule

DEFAULT_OUTPUT_DIR = "output"
RESULT_DIR_NAME = "results"


@dataclass
class AnalysisResult:
    """Textual result of an analysis or operation."""
    result_type: str
    content: str


@dataclass
class HistoryEntry:
    """One record of an executed operation."""
    operation_name: str
    timestamp: datetime
    saved_path: Optional[str] = None
    result: Optional[AnalysisResult] = None


class CommandSession:
    """Holds loaded datasets, the active dataset, formatting rules and history."""

    def __init__(self, output_dir: str = DEFAULT_OUTPUT_DIR):
        self.start_time = datetime.now()
        self.output_dir = output_dir
        self.datasets: Dict[str, pd.DataFrame] = {}
        self.active_name: Optional[str] = None
        self.source_file: Optional[str] = None
        self.format_rule = FormattingRule()
        self.history: List[HistoryEntry] = []

    def has_data(self) -> bool:
        return self.active_name is not None and self.active_name in self.datasets

    def active_df(self) -> pd.DataFrame:
        if not self.has_data():
            raise ValueError("当前没有可用的数据集。")
        return self.datasets[self.active_name]

    def unique_name(self, base: str) -> str:
        if base not in self.datasets:
            return base
        counter = 2
        while f"{base}({counter})" in self.datasets:
            counter += 1
        return f"{base}({counter})"

    def set_dataset(self, name: str, df: pd.DataFrame, make_active: bool = True) -> str:
        final_name = self.unique_name(name)
        self.datasets[final_name] = df
        if make_active or self.active_name is None:
            self.active_name = final_name
        return final_name

    def record(self, operation_name: str, result: Optional[AnalysisResult] = None) -> HistoryEntry:
        entry = HistoryEntry(operation_name=operation_name, timestamp=datetime.now(),
                             saved_path=None, result=result)
        self.history.append(entry)
        return entry

    def save_result(self, entry: HistoryEntry) -> str:
        """Save the textual result of a history entry to a .txt file."""
        if entry.result is None:
            raise ValueError("该历史记录没有可保存的结果。")
        directory = os.path.join(self.output_dir, RESULT_DIR_NAME)
        try:
            os.makedirs(directory, exist_ok=True)
        except OSError as exc:
            raise ValueError(f"无法创建保存目录：{exc}") from exc
        safe_op = re.sub(r'[\\/:*?"<>|\s]+', "_", entry.operation_name)
        stamp = entry.timestamp.strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(directory, f"{stamp}_{safe_op}.txt")
        try:
            with open(path, "w", encoding="utf-8-sig") as handle:
                handle.write(entry.result.content)
        except OSError as exc:
            raise ValueError(f"保存结果失败：{exc}") from exc
        entry.saved_path = os.path.abspath(path)
        return entry.saved_path

    @staticmethod
    def load_result_file(path: str) -> AnalysisResult:
        """Load a previously saved result file."""
        if not os.path.isfile(path):
            raise ValueError("结果文件不存在，请检查路径。")
        if not path.lower().endswith(".txt"):
            raise ValueError("结果文件应为 .txt 格式。")
        try:
            with open(path, encoding="utf-8-sig") as handle:
                content = handle.read()
        except OSError as exc:
            raise ValueError(f"读取结果文件失败：{exc}") from exc
        return AnalysisResult(result_type="loaded", content=content)

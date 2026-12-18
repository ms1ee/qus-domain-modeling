"""Session state: datasets, formatting rules, operation history and saved results."""
import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import pandas as pd

from formatter import FormattingRule


@dataclass
class Dataset:
    name: str
    df: pd.DataFrame
    source_sheet: Optional[str]
    imported_at: datetime


@dataclass
class OperationRecord:
    timestamp: datetime
    operation_type: str
    parameters: str


@dataclass
class SavedResult:
    file_path: str
    saved_at: datetime
    content: str


class Session:
    """Holds all in-memory state of one interactive session."""

    def __init__(self):
        self.started_at = datetime.now()
        self.current_function = "主菜单"
        self.datasets: Dict[str, Dataset] = {}
        self.current_name: Optional[str] = None
        self.preview_rows: int = 10
        self.formatting_rules: List[FormattingRule] = []
        self.history: List[OperationRecord] = []
        self.last_result: Optional[Tuple[str, str]] = None
        self.results_dir = os.path.join(os.getcwd(), "results")

    # ----- datasets -------------------------------------------------
    @property
    def current(self) -> Optional[Dataset]:
        if self.current_name is None:
            return None
        return self.datasets.get(self.current_name)

    def unique_name(self, base: str) -> str:
        name = base
        counter = 2
        while name in self.datasets:
            name = f"{base}({counter})"
            counter += 1
        return name

    def add_dataset(self, base_name: str, df: pd.DataFrame, source_sheet: Optional[str] = None) -> Dataset:
        name = self.unique_name(base_name)
        dataset = Dataset(name=name, df=df, source_sheet=source_sheet, imported_at=datetime.now())
        self.datasets[name] = dataset
        return dataset

    def set_current(self, name: str) -> None:
        if name not in self.datasets:
            raise ValueError(f"数据集不存在：{name}")
        self.current_name = name

    def set_current_df(self, df: pd.DataFrame) -> None:
        dataset = self.current
        if dataset is None:
            raise ValueError("当前没有已导入的数据。")
        dataset.df = df

    # ----- history --------------------------------------------------
    def record(self, operation_type: str, parameters: str) -> OperationRecord:
        entry = OperationRecord(timestamp=datetime.now(), operation_type=operation_type, parameters=parameters)
        self.history.append(entry)
        return entry

    # ----- saved results --------------------------------------------
    def save_result(self, title: str, content: str) -> SavedResult:
        os.makedirs(self.results_dir, exist_ok=True)
        now = datetime.now()
        safe_title = re.sub(r"[^\w\u4e00-\u9fff]+", "_", title).strip("_")[:40] or "结果"
        path = os.path.join(self.results_dir, f"{now:%Y%m%d_%H%M%S_%f}_{safe_title}.txt")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return SavedResult(file_path=os.path.abspath(path), saved_at=now, content=content)

    def list_saved_results(self) -> List[str]:
        if not os.path.isdir(self.results_dir):
            return []
        names = sorted(f for f in os.listdir(self.results_dir) if f.lower().endswith(".txt"))
        return [os.path.join(self.results_dir, n) for n in names]

    def load_result(self, path: str) -> SavedResult:
        if not os.path.isfile(path):
            raise ValueError(f"结果文件不存在：{path}")
        with open(path, "r", encoding="utf-8") as handle:
            content = handle.read()
        saved_at = datetime.fromtimestamp(os.path.getmtime(path))
        return SavedResult(file_path=os.path.abspath(path), saved_at=saved_at, content=content)

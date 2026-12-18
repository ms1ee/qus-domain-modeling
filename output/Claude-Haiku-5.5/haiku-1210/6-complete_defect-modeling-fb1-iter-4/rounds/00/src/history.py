"""操作历史记录、历史结果保存与加载模块。"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
from dataclasses import asdict, dataclass
from typing import List

import pandas as pd

from data_io import export_to_excel, load_table


@dataclass
class HistoryEntry:
    """单条操作历史记录。"""

    timestamp: str
    operationType: str
    resultPath: str = ""


class OperationHistory:
    """操作历史管理：记录、持久化、保存结果、加载结果与展示。"""

    def __init__(self, base_dir: str = "output") -> None:
        self.base_dir = os.path.abspath(base_dir)
        self.results_dir = os.path.join(self.base_dir, "results")
        self.history_file = os.path.join(self.base_dir, "history.json")
        self.entries: List[HistoryEntry] = []
        self._load()

    @property
    def entry_count(self) -> int:
        return len(self.entries)

    def _load(self) -> None:
        if not os.path.isfile(self.history_file):
            return
        try:
            with open(self.history_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            self.entries = [HistoryEntry(**item) for item in data]
        except (OSError, ValueError, TypeError):
            self.entries = []

    def _save(self) -> None:
        try:
            os.makedirs(self.base_dir, exist_ok=True)
            with open(self.history_file, "w", encoding="utf-8") as fh:
                json.dump([asdict(e) for e in self.entries], fh, ensure_ascii=False, indent=2)
        except OSError as exc:
            print(f"警告：历史记录写入失败：{exc}")

    def record(self, operation_type: str, result_path: str = "") -> HistoryEntry:
        """记录一次操作。"""
        entry = HistoryEntry(
            timestamp=dt.datetime.now().isoformat(timespec="seconds"),
            operationType=operation_type,
            resultPath=result_path,
        )
        self.entries.append(entry)
        self._save()
        return entry

    def save_result(self, df: pd.DataFrame, operation_type: str) -> str:
        """将结果保存为 Excel 文件并记录历史，返回文件绝对路径。"""
        safe_op = re.sub(r'[\\/:*?"<>|\s]+', "_", operation_type)
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(self.results_dir, f"{safe_op}_{stamp}.xlsx")
        saved = export_to_excel(path, {"结果": df})
        self.record(operation_type, saved)
        return saved

    def load_result(self, path: str) -> pd.DataFrame:
        """加载历史结果文件（.xlsx/.xls/.csv）。"""
        return load_table(path)

    def list_entries(self) -> List[str]:
        """返回格式化后的历史记录文本列表。"""
        lines: List[str] = []
        for index, entry in enumerate(self.entries, 1):
            location = entry.resultPath if entry.resultPath else "无结果文件"
            lines.append(f"{index}. [{entry.timestamp}] {entry.operationType} - {location}")
        return lines

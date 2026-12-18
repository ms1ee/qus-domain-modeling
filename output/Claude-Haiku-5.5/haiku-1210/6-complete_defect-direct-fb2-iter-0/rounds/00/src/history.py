"""操作历史记录的管理、显示、保存与加载。"""
from __future__ import annotations

import os
import pickle
from dataclasses import dataclass
from datetime import datetime
from typing import Any, List

import pandas as pd

from .utils import print_info


@dataclass
class HistoryEntry:
    time: str
    operation: str
    summary: str
    result: Any = None


class HistoryManager:
    """保存每次操作的结果，支持查看、保存与加载。"""

    def __init__(self) -> None:
        self._entries: List[HistoryEntry] = []

    def __len__(self) -> int:
        return len(self._entries)

    @property
    def entries(self) -> List[HistoryEntry]:
        return list(self._entries)

    def add(self, operation: str, summary: str, result: Any = None) -> int:
        entry = HistoryEntry(
            time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation=operation,
            summary=summary,
            result=result,
        )
        self._entries.append(entry)
        return len(self._entries) - 1

    def get(self, index: int) -> HistoryEntry:
        if not 0 <= index < len(self._entries):
            raise IndexError("历史记录序号超出范围。")
        return self._entries[index]

    def show(self) -> None:
        if not self._entries:
            print_info("暂无历史记录。")
            return
        print(f"{'序号':<6}{'时间':<22}{'操作':<16}摘要")
        for i, entry in enumerate(self._entries, 1):
            print(f"{i:<6}{entry.time:<22}{entry.operation:<16}{entry.summary}")

    def save_result(self, index: int, path: str) -> str:
        """保存历史结果：.xlsx（仅表格结果）或 .pkl（任意结果）。"""
        entry = self.get(index)
        path = os.path.abspath(path.strip().strip('"'))
        ext = os.path.splitext(path)[1].lower()
        if ext == ".xlsx":
            if not isinstance(entry.result, pd.DataFrame):
                raise ValueError("该历史结果不是表格数据，只能保存为 .pkl 文件。")
            entry.result.to_excel(path, index=False, engine="openpyxl")
        else:
            if ext != ".pkl":
                path += ".pkl"
            with open(path, "wb") as fh:
                pickle.dump(entry, fh)
        return path

    def load_result(self, path: str) -> int:
        """从 .pkl 文件加载历史结果并追加到历史列表，返回新记录的序号（0 基）。"""
        path = os.path.abspath(path.strip().strip('"'))
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        with open(path, "rb") as fh:
            entry = pickle.load(fh)
        if not isinstance(entry, HistoryEntry):
            raise ValueError("该文件不是有效的历史结果文件。")
        self._entries.append(entry)
        return len(self._entries) - 1

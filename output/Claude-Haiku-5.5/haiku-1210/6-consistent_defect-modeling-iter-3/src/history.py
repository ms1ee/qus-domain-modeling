"""历史记录模块：操作记录、结果保存、历史记录的保存与加载。"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import List

import pandas as pd


@dataclass
class HistoryEntry:
    operation_type: str
    timestamp: str
    result_path: str


class HistoryManager:
    RESULT_DIR_NAME = "results"

    def __init__(self, output_dir: str) -> None:
        self.output_dir = os.path.abspath(output_dir)
        self.session_start = datetime.now()
        self.entries: List[HistoryEntry] = []

    def record(self, operation_type: str, result_path: str = "") -> HistoryEntry:
        entry = HistoryEntry(
            operation_type=operation_type,
            timestamp=datetime.now().isoformat(timespec="seconds"),
            result_path=result_path,
        )
        self.entries.append(entry)
        return entry

    def save_result(self, df: pd.DataFrame, operation_type: str) -> str:
        """将结果保存为Excel文件并记录到历史中，返回文件路径。"""
        result_dir = os.path.join(self.output_dir, self.RESULT_DIR_NAME)
        os.makedirs(result_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        safe_op = re.sub(r'[\\/:*?"<>|\s]+', "_", operation_type)
        path = os.path.abspath(os.path.join(result_dir, f"{safe_op}_{stamp}.xlsx"))
        df.to_excel(path, index=False)
        self.record(operation_type, path)
        return path

    def save_history(self, path: str) -> str:
        """将历史记录保存为JSON文件。"""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump([asdict(entry) for entry in self.entries], handle, ensure_ascii=False, indent=2)
        return os.path.abspath(path)

    def load_history(self, path: str) -> int:
        """从JSON文件加载历史记录（追加到当前记录中），返回加载条数。"""
        try:
            with open(path, "r", encoding="utf-8") as handle:
                items = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"无法读取历史记录文件：{exc}") from None
        if not isinstance(items, list):
            raise ValueError("历史记录文件格式不正确。")
        loaded = 0
        for item in items:
            if not isinstance(item, dict) or not {"operation_type", "timestamp", "result_path"} <= set(item):
                raise ValueError("历史记录文件中存在格式不正确的条目。")
            self.entries.append(HistoryEntry(
                operation_type=str(item["operation_type"]),
                timestamp=str(item["timestamp"]),
                result_path=str(item["result_path"]),
            ))
            loaded += 1
        return loaded

    def load_result(self, path: str) -> pd.DataFrame:
        """加载已保存的结果文件（Excel）。"""
        try:
            return pd.read_excel(path)
        except Exception as exc:
            raise ValueError(f"无法读取结果文件：{exc}") from None

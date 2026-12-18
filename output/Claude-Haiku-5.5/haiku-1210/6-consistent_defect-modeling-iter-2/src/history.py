"""操作历史模块：记录操作结果，支持保存、加载与展示。"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import pandas as pd


@dataclass
class HistoryRecord:
    operation_type: str
    timestamp: datetime
    data: Optional[pd.DataFrame] = None
    result_path: str = ""
    saved: bool = False


class OperationHistory:
    def __init__(self):
        self.created_at = datetime.now()
        self._records: list = []

    def __len__(self) -> int:
        return len(self._records)

    def add(self, operation_type: str, data: Optional[pd.DataFrame]) -> HistoryRecord:
        record = HistoryRecord(
            operation_type=operation_type,
            timestamp=datetime.now(),
            data=data.copy() if data is not None else None,
        )
        self._records.append(record)
        return record

    def records(self) -> list:
        return list(self._records)

    def _get(self, index: int) -> HistoryRecord:
        if index < 0 or index >= len(self._records):
            raise ValueError("历史记录编号无效。")
        return self._records[index]

    def save_result(self, index: int, output_dir: str) -> str:
        """将历史结果保存为 Excel 文件，返回保存路径。"""
        record = self._get(index)
        if record.data is None:
            raise ValueError("该历史记录没有可保存的结果。")
        os.makedirs(output_dir, exist_ok=True)
        stamp = record.timestamp.strftime("%Y%m%d_%H%M%S")
        path = os.path.join(output_dir, f"history_{index + 1}_{stamp}.xlsx")
        record.data.to_excel(path, index=False, engine="openpyxl")
        record.result_path = os.path.abspath(path)
        record.saved = True
        return record.result_path

    def load_result(self, index: int) -> pd.DataFrame:
        """加载历史结果：已保存则从文件读取，否则返回内存中的副本。"""
        record = self._get(index)
        if record.saved and record.result_path and os.path.isfile(record.result_path):
            return pd.read_excel(record.result_path, engine="openpyxl")
        if record.data is not None:
            return record.data.copy()
        raise ValueError("该历史记录没有可加载的结果。")

    def describe(self) -> list:
        lines = []
        for i, record in enumerate(self._records, 1):
            shape = "无数据" if record.data is None else f"{record.data.shape[0]}行×{record.data.shape[1]}列"
            status = f"已保存：{record.result_path}" if record.saved else "未保存"
            lines.append(
                f"{i}. [{record.timestamp.strftime('%Y-%m-%d %H:%M:%S')}] {record.operation_type} | {shape} | {status}"
            )
        return lines

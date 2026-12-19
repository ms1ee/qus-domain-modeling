"""操作历史记录、历史结果保存与加载模块。"""
from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import List

import pandas as pd

from exporter import write_dataframe

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass
class HistoryEntry:
    operation_type: str
    timestamp: str
    result_path: str = ""
    detail: str = ""


class OperationHistory:
    """操作历史：记录、展示、保存与加载。"""

    def __init__(self) -> None:
        self._entries: List[HistoryEntry] = []
        self.saved_at: str = ""

    def add(self, operation_type: str, result_path: str = "", detail: str = "") -> HistoryEntry:
        entry = HistoryEntry(
            operation_type=operation_type,
            timestamp=datetime.now().strftime(TIME_FORMAT),
            result_path=result_path or "",
            detail=detail or "",
        )
        self._entries.append(entry)
        return entry

    def entries(self) -> List[HistoryEntry]:
        return list(self._entries)

    def is_empty(self) -> bool:
        return len(self._entries) == 0

    def format_lines(self) -> List[str]:
        if self.is_empty():
            return ["暂无操作历史记录。"]
        lines = []
        for index, entry in enumerate(self._entries, 1):
            text = f"[{index}] {entry.timestamp}  {entry.operation_type}"
            if entry.detail:
                text += f"  | {entry.detail}"
            if entry.result_path:
                text += f"  | 结果：{entry.result_path}"
            lines.append(text)
        return lines

    def save(self, path: str) -> str:
        folder = os.path.dirname(os.path.abspath(path))
        os.makedirs(folder, exist_ok=True)
        self.saved_at = datetime.now().strftime(TIME_FORMAT)
        payload = {
            "savedAt": self.saved_at,
            "entries": [asdict(e) for e in self._entries],
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        return path

    def load(self, path: str) -> int:
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史记录文件不存在：{path}")
        with open(path, "r", encoding="utf-8") as fh:
            try:
                payload = json.load(fh)
            except json.JSONDecodeError as exc:
                raise ValueError("历史记录文件格式错误") from exc
        items = payload.get("entries") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            raise ValueError("历史记录文件格式错误")
        self._entries = [
            HistoryEntry(
                operation_type=str(item.get("operation_type", "")),
                timestamp=str(item.get("timestamp", "")),
                result_path=str(item.get("result_path", "")),
                detail=str(item.get("detail", "")),
            )
            for item in items
        ]
        self.saved_at = str(payload.get("savedAt", ""))
        return len(self._entries)


def save_result(df: pd.DataFrame, results_dir: str, label: str, fmt: str = "xlsx") -> str:
    """保存分析/处理结果到结果目录，返回文件路径。"""
    safe_label = re.sub(r'[\\/:*?"<>|\s]+', "_", label).strip("_") or "结果"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path = os.path.join(results_dir, f"{safe_label}_{stamp}.{fmt}")
    return write_dataframe(df, path)


def load_result(path: str) -> pd.DataFrame:
    """加载历史结果文件（.xlsx 或 .csv）。"""
    path = path.strip().strip('"')
    if not os.path.isfile(path):
        raise FileNotFoundError(f"结果文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        return pd.read_excel(path)
    if ext == ".csv":
        return pd.read_csv(path, encoding="utf-8-sig")
    raise ValueError("仅支持加载 .xlsx 或 .csv 格式的结果文件")


def list_saved_results(results_dir: str) -> List[str]:
    """列出结果目录中的已保存结果文件。"""
    if not os.path.isdir(results_dir):
        return []
    return sorted(
        f for f in os.listdir(results_dir)
        if os.path.splitext(f)[1].lower() in (".xlsx", ".csv")
    )

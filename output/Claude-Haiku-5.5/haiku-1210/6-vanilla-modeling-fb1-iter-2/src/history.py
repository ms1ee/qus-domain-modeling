"""Operation history recording, saving/loading and result persistence."""

import json
import os
from dataclasses import dataclass
from datetime import datetime
from typing import List

import pandas as pd

from src import exporter as ex


@dataclass
class HistoryEntry:
    timestamp: str
    operation_type: str
    result_path: str


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class OperationHistory:
    def __init__(self) -> None:
        self.saved_at: str = ""
        self.entries: List[HistoryEntry] = []

    def record(self, operation_type: str, result_path: str = "") -> None:
        self.entries.append(HistoryEntry(_now(), operation_type, result_path or ""))

    def describe(self) -> List[str]:
        lines = []
        for i, entry in enumerate(self.entries, 1):
            line = f"{i}. [{entry.timestamp}] {entry.operation_type}"
            if entry.result_path:
                line += f" -> {entry.result_path}"
            lines.append(line)
        return lines

    def save(self, path: str) -> str:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        self.saved_at = _now()
        data = {
            "savedAt": self.saved_at,
            "entries": [
                {"timestamp": e.timestamp, "operationType": e.operation_type,
                 "resultPath": e.result_path}
                for e in self.entries
            ],
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        return path

    @classmethod
    def load(cls, path: str) -> "OperationHistory":
        if not os.path.isfile(path):
            raise ValueError(f"历史记录文件不存在：{path}")
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError("历史记录文件格式错误，无法解析。") from exc
        if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
            raise ValueError("历史记录文件结构不正确。")
        history = cls()
        history.saved_at = str(data.get("savedAt", ""))
        for item in data["entries"]:
            if not isinstance(item, dict):
                raise ValueError("历史记录条目格式不正确。")
            history.entries.append(HistoryEntry(
                str(item.get("timestamp", "")),
                str(item.get("operationType", "")),
                str(item.get("resultPath", "")),
            ))
        return history


def save_result(df: pd.DataFrame, output_dir: str, operation_name: str) -> str:
    """Persist an operation result as a CSV file and return its path."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{ex.safe_filename(operation_name)}_{stamp}.csv"
    path = ex.unique_path(os.path.join(output_dir, filename))
    return ex.export_csv(df, path, ",", "utf-8-sig")


def load_result_csv(path: str) -> pd.DataFrame:
    if not os.path.isfile(path):
        raise ValueError(f"结果文件不存在：{path}")
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("无法识别结果文件编码。")

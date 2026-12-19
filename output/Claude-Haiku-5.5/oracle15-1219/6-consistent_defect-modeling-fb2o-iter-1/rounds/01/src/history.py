"""操作历史记录与历史结果的保存、加载、展示。"""
import json
import os
import re
from datetime import datetime

import pandas as pd

from models import HistoryEntry


class OperationHistory:
    """操作历史记录容器。"""

    def __init__(self):
        self._entries = []

    @property
    def entries(self) -> list:
        return list(self._entries)

    @property
    def entry_count(self) -> int:
        return len(self._entries)

    def add(self, operation_type: str, result_path: str = "") -> HistoryEntry:
        entry = HistoryEntry(operation_type=operation_type,
                             timestamp=datetime.now(),
                             result_path=result_path or "")
        self._entries.append(entry)
        return entry

    def replace_entries(self, entries: list) -> None:
        self._entries = list(entries)


def save_history_file(entries: list, file_path: str) -> str:
    """将操作历史保存为 JSON 文件。"""
    directory = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(directory, exist_ok=True)
    payload = [entry.to_dict() for entry in entries]
    with open(file_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    return file_path


def load_history_file(file_path: str) -> list:
    """从 JSON 文件加载操作历史。"""
    if not os.path.isfile(file_path):
        raise ValueError(f"历史文件不存在：{file_path}")
    try:
        with open(file_path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        return [HistoryEntry.from_dict(item) for item in payload]
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise ValueError("历史文件格式错误，无法加载。") from exc


def save_result_table(df: pd.DataFrame, output_dir: str, name: str) -> str:
    """将处理结果保存为 Excel 文件，返回文件路径。"""
    os.makedirs(output_dir, exist_ok=True)
    safe_name = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name)).strip("_") or "result"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path = os.path.join(output_dir, f"{safe_name}_{stamp}.xlsx")
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="结果", index=False)
    return path


def load_result_table(path: str) -> pd.DataFrame:
    """加载历史保存的结果文件。"""
    if not os.path.isfile(path):
        raise ValueError(f"结果文件不存在：{path}")
    return pd.read_excel(path, sheet_name=0)


def list_saved_results(output_dir: str) -> list:
    """列出输出目录中已保存的结果文件（按修改时间排序）。"""
    if not os.path.isdir(output_dir):
        return []
    files = [os.path.join(output_dir, name) for name in os.listdir(output_dir)
             if name.lower().endswith(".xlsx")]
    return sorted(files, key=os.path.getmtime)

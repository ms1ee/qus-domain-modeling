"""会话状态管理：当前工作数据、操作历史记录的保存与加载、结果文件管理。"""
import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Optional

import pandas as pd

from data_loader import Workbook

DEFAULT_OUTPUT_DIR = os.path.join(os.getcwd(), "output")


@dataclass
class HistoryEntry:
    """单条操作历史记录。"""
    timestamp: str
    operation_type: str
    result_summary: str
    worksheet: str = ""


class OperationHistory:
    """操作历史记录，限制最大条数，支持保存与加载。"""

    def __init__(self, max_entries=200):
        if max_entries <= 0:
            raise ValueError("历史记录上限必须为正整数。")
        self.max_entries = max_entries
        self.entries = []

    def add(self, operation_type, result_summary, worksheet=""):
        self.entries.append(HistoryEntry(
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation_type, result_summary, worksheet))
        overflow = len(self.entries) - self.max_entries
        if overflow > 0:
            del self.entries[:overflow]

    def clear(self):
        self.entries.clear()

    def save(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        payload = {
            "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "entries": [asdict(e) for e in self.entries],
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        return len(self.entries)

    def load(self, path):
        if not os.path.isfile(path):
            raise ValueError(f"历史记录文件不存在：{path}")
        try:
            with open(path, encoding="utf-8") as fh:
                payload = json.load(fh)
        except ValueError as exc:
            raise ValueError("历史记录文件不是有效的 JSON 格式。") from exc
        raw = payload.get("entries") if isinstance(payload, dict) else None
        if not isinstance(raw, list):
            raise ValueError("历史记录文件格式不正确。")
        entries = []
        for item in raw:
            if not isinstance(item, dict):
                raise ValueError("历史记录文件格式不正确。")
            try:
                entries.append(HistoryEntry(
                    str(item["timestamp"]),
                    str(item["operation_type"]),
                    str(item["result_summary"]),
                    str(item.get("worksheet", "")),
                ))
            except KeyError as exc:
                raise ValueError(f"历史记录缺少字段：{exc}") from exc
        self.entries = entries[-self.max_entries:]
        return len(self.entries)


class Session:
    """应用会话：维护工作簿、当前工作表数据、历史记录与当前功能。"""

    def __init__(self):
        self.start_time = datetime.now()
        self.current_function = "主菜单"
        self.history = OperationHistory()
        self.workbook: Optional[Workbook] = None
        self.sheets = {}
        self.current_sheet = None
        self.original_data: Optional[pd.DataFrame] = None
        self.data: Optional[pd.DataFrame] = None
        self.output_dir = DEFAULT_OUTPUT_DIR

    def require_data(self):
        if self.data is None:
            raise ValueError("请先在“数据导入”中加载数据。")
        return self.data

    def load_sheet(self, name, df):
        """将指定工作表设为当前工作表。"""
        self.current_sheet = name
        self.sheets[name] = df
        self.original_data = df.copy()
        self.data = df.copy()

    def clear_data(self):
        self.sheets = {}
        self.current_sheet = None
        self.original_data = None
        self.data = None

    def update_data(self, df, operation, summary):
        """替换当前工作数据并记录历史。"""
        self.data = df
        self.history.add(operation, summary, self.current_sheet or "")

    def reset_data(self):
        if self.original_data is None:
            raise ValueError("没有可恢复的原始数据。")
        self.data = self.original_data.copy()
        self.history.add("恢复原始数据", "已恢复为导入时的原始数据", self.current_sheet or "")

    def save_result(self, name, df):
        """将结果保存为 CSV 文件到输出目录，返回文件路径。"""
        os.makedirs(self.output_dir, exist_ok=True)
        safe = "".join(ch if ch not in '\\/:*?"<>|' else "_" for ch in str(name)).strip() or "结果"
        path = os.path.join(self.output_dir, f"{safe}.csv")
        df.to_csv(path, index=False, encoding="utf-8-sig")
        return path


def load_result(path):
    """加载已保存的结果文件（CSV）。"""
    if not os.path.isfile(path):
        raise ValueError(f"结果文件不存在：{path}")
    return pd.read_csv(path, encoding="utf-8-sig")

"""操作历史记录管理：记录、查看、保存与加载。"""
import datetime as dt
import json
import os
from dataclasses import dataclass
from typing import Any

import pandas as pd

RESULT_EXTENSIONS = (".xlsx", ".csv", ".json")
LOAD_EXTENSIONS = (".xlsx", ".xls", ".csv", ".json")


@dataclass
class HistoryEntry:
    entry_id: int
    timestamp: str
    operation: str
    summary: str
    data: Any = None

    def data_type(self):
        if isinstance(self.data, pd.DataFrame):
            return "表格"
        if isinstance(self.data, dict):
            return "字典"
        if self.data is None:
            return "无"
        return "文本"


def _prepare_path(path, extensions, must_exist=False):
    text = str(path).strip().strip('"').strip("'")
    if not text:
        raise ValueError("文件路径不能为空。")
    ext = os.path.splitext(text)[1].lower()
    if ext not in extensions:
        raise ValueError("不支持的文件格式，仅支持：" + "、".join(extensions))
    if must_exist and not os.path.isfile(text):
        raise FileNotFoundError(f"文件不存在：{text}")
    directory = os.path.dirname(os.path.abspath(text))
    os.makedirs(directory, exist_ok=True)
    return text


def _read_table(path, ext):
    if ext == ".csv":
        try:
            return pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            return pd.read_csv(path, encoding="gbk")
    return pd.read_excel(path)


class HistoryManager:
    """管理本次会话中的操作历史与结果。"""

    def __init__(self):
        self._entries = []
        self._next_id = 1

    def add(self, operation, summary, data=None):
        entry = HistoryEntry(
            entry_id=self._next_id,
            timestamp=dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation=str(operation),
            summary=str(summary),
            data=data,
        )
        self._next_id += 1
        self._entries.append(entry)
        return entry

    def entries(self):
        return list(self._entries)

    def get(self, entry_id):
        for entry in self._entries:
            if entry.entry_id == entry_id:
                return entry
        raise ValueError(f"不存在编号为 {entry_id} 的历史记录。")

    def rows(self):
        return [
            {
                "编号": e.entry_id,
                "时间": e.timestamp,
                "操作": e.operation,
                "摘要": e.summary,
                "结果类型": e.data_type(),
            }
            for e in self._entries
        ]

    def save_entry(self, entry_id, path):
        """保存某条记录的结果。表格支持 .xlsx/.csv，字典或文本支持 .json。"""
        entry = self.get(entry_id)
        if entry.data is None:
            raise ValueError("该记录没有可保存的结果数据。")
        text = _prepare_path(path, RESULT_EXTENSIONS)
        ext = os.path.splitext(text)[1].lower()
        if isinstance(entry.data, pd.DataFrame):
            if ext == ".csv":
                entry.data.to_csv(text, index=False, encoding="utf-8-sig")
            elif ext == ".xlsx":
                entry.data.to_excel(text, index=False)
            else:
                raise ValueError("表格结果只能保存为 .xlsx 或 .csv。")
        else:
            if ext != ".json":
                raise ValueError("字典或文本结果只能保存为 .json 文件。")
            with open(text, "w", encoding="utf-8") as f:
                json.dump(entry.data, f, ensure_ascii=False, indent=2, default=str)
        return text

    def load_result(self, path):
        """从文件加载结果并作为新的历史记录添加。"""
        text = _prepare_path(path, LOAD_EXTENSIONS, must_exist=True)
        ext = os.path.splitext(text)[1].lower()
        name = os.path.basename(text)
        if ext == ".json":
            with open(text, "r", encoding="utf-8") as f:
                data = json.load(f)
            return self.add("加载结果", f"从 {name} 加载 JSON 结果", data)
        df = _read_table(text, ext)
        return self.add("加载结果", f"从 {name} 加载表格，共 {len(df)} 行", df)

    def save_index(self, path):
        """保存历史摘要索引（JSON，不含结果数据）。"""
        text = _prepare_path(path, (".json",))
        with open(text, "w", encoding="utf-8") as f:
            json.dump(self.rows(), f, ensure_ascii=False, indent=2)
        return text

    @staticmethod
    def load_index(path):
        """读取历史摘要索引（JSON），返回记录列表。"""
        text = _prepare_path(path, (".json",), must_exist=True)
        with open(text, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list) or not all(isinstance(x, dict) for x in data):
            raise ValueError("历史索引文件格式不正确。")
        return data

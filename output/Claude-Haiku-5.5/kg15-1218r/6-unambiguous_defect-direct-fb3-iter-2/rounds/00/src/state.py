"""应用状态管理：当前数据集、格式规则、操作历史，以及结果的保存与加载。"""

import datetime
import json
import math
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


@dataclass
class HistoryRecord:
    index: int
    time: str
    operation: str
    summary: str
    result: Any = None


class AppState:
    """保存整个程序运行期间的状态。"""

    def __init__(self) -> None:
        self.file_path: Optional[str] = None
        self.worksheets: Dict[str, pd.DataFrame] = {}
        self.current_sheet: Optional[str] = None
        self.df: Optional[pd.DataFrame] = None
        self.format_rules: List[dict] = []
        self.preview_rows: int = 10
        self.output_dir: str = os.path.join(os.getcwd(), "output")
        self.history: List[HistoryRecord] = []

    def set_active_sheet(self, name: str) -> None:
        self.current_sheet = name
        self.df = self.worksheets[name].copy()

    def add_record(self, operation: str, summary: str, result: Any = None) -> HistoryRecord:
        record = HistoryRecord(
            index=len(self.history) + 1,
            time=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation=operation,
            summary=summary,
            result=result,
        )
        self.history.append(record)
        return record

    def get_record(self, index: int) -> HistoryRecord:
        if not self.history:
            raise ValueError("当前没有历史记录。")
        if index < 1 or index > len(self.history):
            raise ValueError(f"历史记录编号超出范围：1 ~ {len(self.history)}")
        return self.history[index - 1]


def to_builtin(obj: Any) -> Any:
    """将 numpy/pandas 对象转换为可 JSON 序列化的内置类型。"""
    if isinstance(obj, pd.DataFrame):
        return to_builtin(obj.to_dict(orient="records"))
    if isinstance(obj, dict):
        return {str(k): to_builtin(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_builtin(v) for v in obj]
    if isinstance(obj, np.generic):
        obj = obj.item()
    if isinstance(obj, float) and math.isnan(obj):
        return None
    if isinstance(obj, (datetime.date, datetime.datetime, pd.Timestamp)):
        return str(obj)
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    return str(obj)


def result_kind(result: Any) -> str:
    if result is None:
        return "无"
    if isinstance(result, pd.DataFrame):
        return "表格"
    if isinstance(result, dict):
        return "字典"
    return "文本"


def save_result(record: HistoryRecord, path: str) -> str:
    """将历史记录中的结果保存为文件。表格保存为 CSV/XLSX，其他保存为 JSON。返回实际文件路径。"""
    if record.result is None:
        raise ValueError("该历史记录没有可保存的结果。")
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    ext = os.path.splitext(path)[1].lower()
    result = record.result
    if isinstance(result, pd.DataFrame):
        if ext == ".xlsx":
            result.to_excel(path, index=False)
        else:
            if ext != ".csv":
                path = os.path.splitext(path)[0] + ".csv"
            result.to_csv(path, index=False, encoding="utf-8-sig")
    else:
        if ext != ".json":
            path = os.path.splitext(path)[0] + ".json"
        payload = {
            "操作": record.operation,
            "摘要": record.summary,
            "时间": record.time,
            "结果": to_builtin(result),
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
    return path


def load_result(path: str) -> Tuple[str, Any]:
    """加载结果文件。返回 (类型, 数据)，类型为 'table' 或 'json'。"""
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        try:
            data = pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            data = pd.read_csv(path, encoding="gbk")
        return "table", data
    if ext == ".xlsx":
        return "table", pd.read_excel(path)
    if ext == ".json":
        with open(path, "r", encoding="utf-8") as fh:
            return "json", json.load(fh)
    raise ValueError("仅支持加载 .csv、.xlsx 或 .json 结果文件。")


def export_history_index(history: List[HistoryRecord], path: str) -> str:
    """导出历史记录索引（不含数据内容）为 JSON 文件。"""
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    items = [
        {
            "编号": r.index,
            "时间": r.time,
            "操作": r.operation,
            "摘要": r.summary,
            "结果类型": result_kind(r.result),
        }
        for r in history
    ]
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(items, fh, ensure_ascii=False, indent=2)
    return path

"""应用状态管理：工作簿、当前数据、格式化导出规则与操作历史。"""

import datetime
import json
import math
import os
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


def to_jsonable(obj: Any) -> Any:
    """将 DataFrame / numpy / 时间等对象转换为可 JSON 序列化的结构。"""
    if isinstance(obj, pd.DataFrame):
        return [to_jsonable(rec) for rec in obj.to_dict(orient="records")]
    if isinstance(obj, pd.Series):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_jsonable(v) for v in obj]
    if obj is None or isinstance(obj, (str, bool)):
        return obj
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        value = float(obj)
        return value if math.isfinite(value) else None
    if obj is pd.NaT:
        return None
    if isinstance(obj, (datetime.datetime, datetime.date)):
        return obj.isoformat()
    return str(obj)


class AppState:
    def __init__(self) -> None:
        self.source_path: Optional[str] = None
        self.workbook: Dict[str, pd.DataFrame] = {}
        self.active_sheet: Optional[str] = None
        self.df: Optional[pd.DataFrame] = None
        self.format_rules: List[Tuple[str, Callable[[pd.DataFrame], pd.DataFrame]]] = []
        self.history: List[Dict[str, Any]] = []
        self.preview_rows: int = 10

    def has_data(self) -> bool:
        return self.df is not None

    def set_workbook(self, path: str, sheets: Dict[str, pd.DataFrame]) -> None:
        self.source_path = path
        self.workbook = dict(sheets)

    def set_active_sheet(self, name: str) -> None:
        if name not in self.workbook:
            raise KeyError(f"工作表不存在：{name}")
        self.active_sheet = name
        self.df = self.workbook[name].copy()

    def record(self, operation: str, summary: str, result: Any = None) -> int:
        index = len(self.history) + 1
        self.history.append({
            "编号": index,
            "时间": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": operation,
            "摘要": summary,
            "结果": result,
            "来源": "本次会话",
        })
        return index

    def get_record(self, index: int) -> Optional[Dict[str, Any]]:
        if 1 <= index <= len(self.history):
            return self.history[index - 1]
        return None

    def save_history(self, path: str) -> int:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        payload = [{
            "编号": rec["编号"],
            "时间": rec["时间"],
            "操作": rec["操作"],
            "摘要": rec["摘要"],
            "结果": to_jsonable(rec["结果"]),
        } for rec in self.history]
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        return len(payload)

    def load_history(self, path: str) -> int:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式不正确。")
        loaded = 0
        for item in data:
            if not isinstance(item, dict) or "操作" not in item:
                raise ValueError("历史记录文件格式不正确。")
            self.history.append({
                "编号": len(self.history) + 1,
                "时间": item.get("时间", ""),
                "操作": item.get("操作", ""),
                "摘要": item.get("摘要", ""),
                "结果": item.get("结果"),
                "来源": "加载文件",
            })
            loaded += 1
        return loaded

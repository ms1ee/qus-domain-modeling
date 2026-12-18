"""应用状态管理：数据集、格式规则与操作历史。"""
import datetime
import json
import math

import numpy as np
import pandas as pd


def to_serializable(obj):
    """将对象转换为可 JSON 序列化的结构。"""
    if isinstance(obj, pd.DataFrame):
        return {
            "__type__": "dataframe",
            "columns": [str(c) for c in obj.columns],
            "records": [{str(k): to_serializable(v) for k, v in rec.items()}
                        for rec in obj.to_dict("records")],
        }
    if isinstance(obj, pd.Series):
        return {str(k): to_serializable(v) for k, v in obj.items()}
    if isinstance(obj, dict):
        return {str(k): to_serializable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_serializable(v) for v in obj]
    if obj is None or isinstance(obj, (bool, str)):
        return obj
    if isinstance(obj, np.generic):
        return to_serializable(obj.item())
    try:
        if pd.isna(obj):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(obj, int):
        return obj
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, (datetime.datetime, datetime.date)):
        return obj.isoformat()
    return str(obj)


class AppState:
    """保存工作簿、当前数据集、导出格式规则与操作历史。"""

    def __init__(self):
        self.source_path = None
        self.sheets = {}
        self.current_sheet = None
        self.current_df = None
        self.format_rules = []
        self.history = []

    def load_sheets(self, path, sheets):
        self.source_path = path
        self.sheets = dict(sheets)
        self.format_rules = []
        first = next(iter(self.sheets))
        self.select_sheet(first)

    def select_sheet(self, name):
        if name not in self.sheets:
            raise ValueError(f"工作表 '{name}' 未导入。")
        self.current_sheet = name
        self.current_df = self.sheets[name].copy()

    def log(self, action, summary, result=None):
        entry = {
            "time": datetime.datetime.now().isoformat(timespec="seconds"),
            "action": action,
            "summary": summary,
            "result": to_serializable(result) if result is not None else None,
        }
        self.history.append(entry)

    def save_history(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.history, f, ensure_ascii=False, indent=2)

    def load_history(self, path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式错误。")
        for entry in data:
            if not isinstance(entry, dict) or "action" not in entry:
                raise ValueError("历史记录文件内容格式错误。")
        self.history.extend(data)
        return len(data)

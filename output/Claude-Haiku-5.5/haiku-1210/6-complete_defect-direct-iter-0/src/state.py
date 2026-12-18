"""应用状态与操作历史管理模块（含历史结果的保存与加载）。"""

import datetime
import json
import math

import numpy as np
import pandas as pd

from .data_processor import new_format_config

HISTORY_VERSION = 1


class AppState:
    """保存原始数据、当前工作数据、导出格式规则与操作历史。"""

    def __init__(self):
        self.file_path = None
        self.sheets = {}
        self.working = {}
        self.current_sheet = None
        self.preview_rows = 5
        self.format_config = new_format_config()
        self.history = []

    @property
    def current_df(self):
        if self.current_sheet is None:
            return None
        return self.working.get(self.current_sheet)

    def load_workbook(self, path, sheets):
        """载入一批工作表（原始数据与工作副本），并将第一个工作表设为当前工作表。"""
        if not sheets:
            raise ValueError("没有可导入的工作表。")
        self.file_path = path
        self.sheets = dict(sheets)
        self.working = {name: df.copy() for name, df in sheets.items()}
        self.current_sheet = next(iter(sheets))

    def set_working(self, df):
        if self.current_sheet is None:
            raise RuntimeError("尚未导入数据。")
        self.working[self.current_sheet] = df

    def reset_current(self):
        """恢复当前工作表为原始数据。"""
        if self.current_sheet is None:
            raise RuntimeError("尚未导入数据。")
        self.working[self.current_sheet] = self.sheets[self.current_sheet].copy()

    def add_history(self, operation, summary, result=None):
        self.history.append({
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result": result,
        })

    def save_history(self, path):
        records = [
            {
                "time": record["time"],
                "operation": record["operation"],
                "summary": record["summary"],
                "result": _serialize_result(record["result"]),
            }
            for record in self.history
        ]
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"version": HISTORY_VERSION, "records": records},
                      handle, ensure_ascii=False, indent=2)
        return path

    def load_history(self, path, append=True):
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
            raise ValueError("历史文件格式不正确。")
        records = []
        for item in payload["records"]:
            if not isinstance(item, dict):
                raise ValueError("历史文件格式不正确。")
            records.append({
                "time": str(item.get("time", "")),
                "operation": str(item.get("operation", "")),
                "summary": str(item.get("summary", "")),
                "result": _deserialize_result(item.get("result")),
            })
        if append:
            self.history.extend(records)
        else:
            self.history = records
        return len(records)


def _jsonable(value):
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, np.generic):
        value = value.item()
    if pd.api.types.is_scalar(value) and pd.isna(value):
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, (pd.Timestamp, datetime.datetime, datetime.date)):
        return str(value)
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _serialize_result(result):
    if result is None:
        return None
    if isinstance(result, pd.DataFrame):
        return {
            "type": "dataframe",
            "columns": [str(c) for c in result.columns],
            "data": [[_jsonable(v) for v in row]
                     for row in result.itertuples(index=False, name=None)],
        }
    if isinstance(result, dict):
        return {"type": "dict", "data": _jsonable(result)}
    return {"type": "text", "data": str(result)}


def _deserialize_result(obj):
    if not obj:
        return None
    kind = obj.get("type")
    if kind == "dataframe":
        return pd.DataFrame(obj.get("data", []), columns=obj.get("columns", []))
    return obj.get("data")

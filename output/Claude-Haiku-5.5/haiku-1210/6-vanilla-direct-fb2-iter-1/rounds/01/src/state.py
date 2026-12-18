"""操作历史记录管理：记录、查看、保存与加载。"""
import datetime
import json
import math
import os

import numpy as np
import pandas as pd

from .utils import AppError

KIND_TABLE = "__table__"


def _jsonable(obj):
    """将任意结果对象转换为可写入JSON的结构。DataFrame 以 table 结构保存。"""
    if isinstance(obj, pd.DataFrame):
        return {
            KIND_TABLE: True,
            "columns": [str(c) for c in obj.columns],
            "rows": [[_jsonable(v) for v in row] for row in obj.itertuples(index=False, name=None)],
        }
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_jsonable(v) for v in obj]
    if obj is pd.NaT:
        return None
    if isinstance(obj, np.generic):
        obj = obj.item()
    if obj is None or isinstance(obj, (bool, int, str)):
        return obj
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, (datetime.date, datetime.datetime)):
        return obj.isoformat()
    return str(obj)


def _restore(obj):
    """从JSON结构还原对象（table 结构还原为 DataFrame）。"""
    if isinstance(obj, dict):
        if obj.get(KIND_TABLE) is True:
            return pd.DataFrame(obj.get("rows", []), columns=obj.get("columns", []))
        return {k: _restore(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_restore(v) for v in obj]
    return obj


class OperationHistory:
    """内存中的操作历史记录列表。"""

    def __init__(self):
        self._records = []
        self._next_id = 1

    def __len__(self) -> int:
        return len(self._records)

    def add(self, operation: str, summary: str, data=None) -> int:
        record = {
            "id": self._next_id,
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "data": data,
        }
        self._records.append(record)
        self._next_id += 1
        return record["id"]

    def records(self) -> list:
        return list(self._records)

    def get(self, record_id: int) -> dict:
        for record in self._records:
            if record["id"] == record_id:
                return record
        raise AppError(f"不存在编号为 {record_id} 的历史记录。")

    def clear(self) -> None:
        self._records = []
        self._next_id = 1

    def save(self, path: str) -> str:
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        payload = {"version": 1, "records": [_jsonable(r) for r in self._records]}
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        return path

    @classmethod
    def load(cls, path: str) -> "OperationHistory":
        if not os.path.isfile(path):
            raise AppError(f"历史记录文件不存在：{path}")
        try:
            with open(path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise AppError("历史记录文件格式错误，无法解析。") from exc
        if not isinstance(payload, dict) or "records" not in payload:
            raise AppError("历史记录文件缺少 records 字段。")
        history = cls()
        for raw in payload["records"]:
            record = {
                "id": int(raw.get("id", history._next_id)),
                "time": str(raw.get("time", "")),
                "operation": str(raw.get("operation", "")),
                "summary": str(raw.get("summary", "")),
                "data": _restore(raw.get("data")),
            }
            history._records.append(record)
            history._next_id = max(history._next_id, record["id"] + 1)
        return history


def format_record_data(data) -> str:
    """将历史记录的结果数据格式化为可读文本。"""
    if data is None:
        return "（无结果数据）"
    if isinstance(data, pd.DataFrame):
        if data.empty:
            return "（空表）"
        return f"共 {len(data)} 行，预览前 20 行：\n" + data.head(20).to_string(index=False)
    return json.dumps(_jsonable(data), ensure_ascii=False, indent=2)


def export_record(record: dict, path: str) -> str:
    """将单条历史记录保存为文件：表格保存为 csv/xlsx，其他结果保存为 json。"""
    data = record.get("data")
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    ext = os.path.splitext(path)[1].lower()
    if isinstance(data, pd.DataFrame):
        if ext == ".xlsx":
            data.to_excel(path, index=False, engine="openpyxl")
        else:
            data.to_csv(path, index=False, encoding="utf-8-sig")
    else:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(_jsonable(data), fh, ensure_ascii=False, indent=2)
    return path

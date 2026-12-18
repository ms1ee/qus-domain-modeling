"""操作历史记录管理：记录、查看、保存与加载。"""
from __future__ import annotations

import json
import math
import os
from datetime import datetime

import pandas as pd


class HistoryError(Exception):
    """历史记录操作错误（中文提示）。"""


def _jsonable(obj):
    """将结果对象转换为可JSON序列化的结构。"""
    if isinstance(obj, pd.DataFrame):
        return json.loads(obj.to_json(orient="split", date_format="iso",
                                      force_ascii=False, default_handler=str))
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if obj is None or isinstance(obj, (bool, str)):
        return obj
    if isinstance(obj, float):
        return None if math.isnan(obj) else obj
    if isinstance(obj, int):
        return obj
    if hasattr(obj, "item"):
        try:
            return _jsonable(obj.item())
        except Exception:
            pass
    return str(obj)


def _encode_result(result):
    if result is None:
        return {"type": "none", "data": None}
    if isinstance(result, pd.DataFrame):
        return {"type": "dataframe", "data": _jsonable(result)}
    if isinstance(result, dict):
        return {"type": "dict", "data": _jsonable(result)}
    return {"type": "text", "data": str(result)}


def _decode_result(payload):
    if not payload:
        return None
    kind = payload.get("type")
    data = payload.get("data")
    if kind == "dataframe" and isinstance(data, dict):
        return pd.DataFrame(data.get("data", []),
                            columns=data.get("columns"),
                            index=data.get("index"))
    if kind == "dict":
        return data
    if kind == "text":
        return data
    return None


class HistoryManager:
    """管理当前会话的操作历史记录。"""

    def __init__(self):
        self._records = []

    def __len__(self):
        return len(self._records)

    def add(self, operation, summary, result=None):
        """新增一条历史记录，result 可为 DataFrame / dict / 文本 / None。"""
        record = {
            "序号": len(self._records) + 1,
            "时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": str(operation),
            "摘要": str(summary),
            "结果": result,
        }
        self._records.append(record)
        return record

    def brief(self):
        """返回不含结果内容的记录摘要列表。"""
        return [{k: v for k, v in r.items() if k != "结果"} for r in self._records]

    def get(self, index):
        """按序号（从1开始）获取完整记录。"""
        if not 1 <= index <= len(self._records):
            raise HistoryError("历史记录序号超出范围。")
        return self._records[index - 1]

    def clear(self):
        self._records = []

    def save(self, path):
        """保存历史记录到JSON文件，返回保存的记录数。"""
        if not path:
            raise HistoryError("保存路径不能为空。")
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        payload = []
        for r in self._records:
            payload.append({
                "序号": r["序号"],
                "时间": r["时间"],
                "操作": r["操作"],
                "摘要": r["摘要"],
                "结果": _encode_result(r["结果"]),
            })
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        except OSError as exc:
            raise HistoryError(f"保存历史记录失败: {exc}") from exc
        return len(payload)

    def load(self, path):
        """从JSON文件加载历史记录（替换当前记录），返回加载的记录数。"""
        if not path or not os.path.isfile(path):
            raise HistoryError("历史记录文件不存在。")
        try:
            with open(path, "r", encoding="utf-8") as f:
                payload = json.load(f)
        except json.JSONDecodeError as exc:
            raise HistoryError("历史记录文件不是合法的JSON格式。") from exc
        except OSError as exc:
            raise HistoryError(f"读取历史记录失败: {exc}") from exc
        if not isinstance(payload, list):
            raise HistoryError("历史记录文件内容格式错误。")
        records = []
        for item in payload:
            if not isinstance(item, dict) or "操作" not in item:
                raise HistoryError("历史记录文件内容不完整。")
            records.append({
                "序号": len(records) + 1,
                "时间": item.get("时间", ""),
                "操作": item.get("操作", ""),
                "摘要": item.get("摘要", ""),
                "结果": _decode_result(item.get("结果")),
            })
        self._records = records
        return len(records)

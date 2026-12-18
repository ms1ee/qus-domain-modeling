"""通用工具函数。"""
from __future__ import annotations

import datetime as _dt
import math

import pandas as pd


def to_text(value) -> str:
    """将任意单元格值转换为文本；缺失值返回空字符串，整数型浮点数去掉小数点。"""
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(value, float):
        if math.isnan(value):
            return ""
        if value.is_integer():
            return str(int(value))
        return str(value)
    if isinstance(value, pd.Timestamp):
        if value == value.normalize():
            return value.strftime("%Y-%m-%d")
        return value.isoformat()
    return str(value)


def now_text() -> str:
    """当前时间的 ISO 8601 文本表示（精确到秒）。"""
    return _dt.datetime.now().isoformat(timespec="seconds")

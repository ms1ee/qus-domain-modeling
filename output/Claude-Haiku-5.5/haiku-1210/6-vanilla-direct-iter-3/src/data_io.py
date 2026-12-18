"""Excel 数据读取、工作表识别、字段类型推断与元数据解析。"""
import datetime
import os
import warnings

import pandas as pd
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype

from analysis import is_numeric_series

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_NUMERIC = "数值型"
TYPE_CATEGORICAL = "分类型"
TYPE_DATE = "日期型"


def is_supported_file(path):
    """判断路径是否为存在的 .xlsx/.xls 文件。"""
    return bool(path) and os.path.isfile(path) and path.lower().endswith(SUPPORTED_EXTENSIONS)


def list_sheet_names(path):
    """返回 Excel 文件中的全部工作表名称。"""
    if not is_supported_file(path):
        raise ValueError("文件不存在或格式不是 .xlsx/.xls")
    try:
        with pd.ExcelFile(path) as excel:
            return [str(name) for name in excel.sheet_names]
    except Exception as exc:
        raise ValueError(f"无法读取Excel文件：{exc}") from exc


def load_sheets(path, sheet_names):
    """读取指定工作表，返回 {工作表名: DataFrame}。字段名统一转换为字符串。"""
    available = list_sheet_names(path)
    result = {}
    for name in sheet_names:
        if name not in available:
            raise ValueError(f"工作表不存在：{name}")
        try:
            frame = pd.read_excel(path, sheet_name=name)
        except Exception as exc:
            raise ValueError(f"读取工作表 {name} 失败：{exc}") from exc
        frame.columns = [str(column) for column in frame.columns]
        result[name] = frame
    return result


def infer_column_type(series):
    """推断字段类型：数值型 / 分类型 / 日期型。"""
    if is_bool_dtype(series):
        return TYPE_CATEGORICAL
    if is_datetime64_any_dtype(series):
        return TYPE_DATE
    if is_numeric_series(series):
        return TYPE_NUMERIC
    values = series.dropna()
    if values.empty:
        return TYPE_CATEGORICAL
    if values.map(lambda value: isinstance(value, datetime.date)).all():
        return TYPE_DATE
    sample = values.astype(str).str.strip().head(300)
    looks_like_date = sample.str.contains(r"\d{1,4}[-/.年]\d{1,2}", regex=True).mean()
    if looks_like_date >= 0.9:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                parsed = pd.to_datetime(sample, errors="coerce")
            if parsed.notna().mean() >= 0.9:
                return TYPE_DATE
        except (ValueError, TypeError, OverflowError):
            pass
    return TYPE_CATEGORICAL


def get_metadata(df):
    """生成元数据表：字段名、数据类型、非空数量、缺失数量、缺失比例。"""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        missing = int(series.isna().sum())
        ratio = (missing / total * 100) if total else 0.0
        rows.append({
            "字段名": str(column),
            "数据类型": infer_column_type(series),
            "非空数量": total - missing,
            "缺失数量": missing,
            "缺失比例": f"{ratio:.2f}%",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空数量", "缺失数量", "缺失比例"])


def preview_data(df, n=10):
    """返回前 n 行数据用于预览。"""
    if n <= 0:
        raise ValueError("预览行数必须为正整数")
    return df.head(n)

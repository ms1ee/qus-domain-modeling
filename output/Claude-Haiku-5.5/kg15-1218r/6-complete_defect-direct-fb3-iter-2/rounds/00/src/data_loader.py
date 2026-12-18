"""数据导入与元数据解析模块。"""
from __future__ import annotations

import os

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


class DataLoadError(Exception):
    """数据读取错误，消息为中文提示。"""


def validate_file_path(path):
    """校验Excel文件路径是否有效。"""
    if not path:
        raise DataLoadError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise DataLoadError(f"文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataLoadError("不支持的文件格式，仅支持 .xlsx 和 .xls 文件。")


def list_sheets(path):
    """识别Excel文件中的工作表名称列表。"""
    validate_file_path(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise DataLoadError(f"读取该文件缺少依赖库: {exc}") from exc
    except Exception as exc:
        raise DataLoadError(f"无法读取Excel文件: {exc}") from exc


def load_sheets(path, sheet_names):
    """读取指定的一个或多个工作表，返回 {工作表名: DataFrame}。"""
    validate_file_path(path)
    if not sheet_names:
        raise DataLoadError("未指定需要导入的工作表。")
    result = {}
    try:
        for name in sheet_names:
            result[name] = pd.read_excel(path, sheet_name=name)
    except ImportError as exc:
        raise DataLoadError(f"读取该文件缺少依赖库: {exc}") from exc
    except Exception as exc:
        raise DataLoadError(f"读取工作表 '{name}' 失败: {exc}") from exc
    return result


def classify_dtype(series):
    """将字段归类为数值型、分类型或日期型。"""
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期型"
    if pd.api.types.is_bool_dtype(series):
        return "分类型"
    if pd.api.types.is_numeric_dtype(series):
        return "数值型"
    return "分类型"


def get_metadata(df):
    """生成数据元数据表：字段名、数据类型、缺失数量与缺失比例。"""
    n = len(df)
    rows = []
    for i, col in enumerate(df.columns):
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "序号": i + 1,
            "字段名": str(col),
            "数据类型": classify_dtype(series),
            "非空数量": n - missing,
            "缺失数量": missing,
            "缺失比例": round(missing / n, 4) if n else 0.0,
        })
    return pd.DataFrame(rows)


def preview_data(df, n):
    """返回前N行数据用于预览。"""
    if not isinstance(n, int) or n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)

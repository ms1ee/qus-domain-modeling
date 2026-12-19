"""Excel import, worksheet discovery and metadata parsing."""

from __future__ import annotations

import os
import warnings

import pandas as pd
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype, is_numeric_dtype

from analysis import CATEGORY_THRESHOLD

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATE_PARSE_RATIO = 0.9
_XLS_HINT = "读取 .xls 文件需要安装 xlrd 库，或请将文件另存为 .xlsx 格式。"


def check_excel_path(path: str) -> None:
    """Validate that the path exists and has a supported extension."""
    if not os.path.isfile(path):
        raise ValueError(f"文件不存在：{path}")
    if not path.lower().endswith(SUPPORTED_EXTENSIONS):
        raise ValueError("文件格式不支持，仅支持 .xlsx 与 .xls")


def list_sheet_names(path: str) -> list:
    """Return all worksheet names of an Excel file."""
    check_excel_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise RuntimeError(_XLS_HINT) from exc


def load_sheets(path: str, sheet_names: list) -> dict:
    """Load the given worksheets into a dict {sheet_name: DataFrame}."""
    check_excel_path(path)
    if not sheet_names:
        raise ValueError("未指定需要导入的工作表")
    try:
        with pd.ExcelFile(path) as workbook:
            return {name: pd.read_excel(workbook, sheet_name=name) for name in sheet_names}
    except ImportError as exc:
        raise RuntimeError(_XLS_HINT) from exc


def classify_column(series: pd.Series) -> str:
    """Return '数值', '日期' or '文本'."""
    if is_bool_dtype(series):
        return "文本"
    if is_numeric_dtype(series):
        return "数值"
    if is_datetime64_any_dtype(series):
        return "日期"
    non_null = series.dropna()
    if non_null.empty:
        return "文本"
    sample = non_null.head(200).astype(str)
    if sample.str.fullmatch(r"\s*\d+\s*").all():
        return "文本"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= DATE_PARSE_RATIO:
        return "日期"
    return "文本"


def column_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Metadata table: field name, data type, missing ratio, distinct count, statistical kind."""
    rows = []
    total = len(df)
    for column in df.columns:
        series = df[column]
        data_type = classify_column(series)
        missing_ratio = float(series.isna().mean()) if total else 0.0
        distinct = int(series.dropna().nunique())
        if data_type == "数值":
            kind = "分类字段" if distinct <= CATEGORY_THRESHOLD else "数值字段"
        elif data_type == "日期":
            kind = "日期字段"
        else:
            kind = "文本字段"
        rows.append({
            "字段名": str(column),
            "数据类型": data_type,
            "缺失比例": f"{missing_ratio * 100:.2f}%",
            "唯一值数": distinct,
            "统计类型": kind,
        })
    return pd.DataFrame(rows)


def preview(df: pd.DataFrame, rows: int = 10) -> pd.DataFrame:
    """First N rows of the data."""
    if rows < 1:
        raise ValueError("预览行数必须大于 0")
    return df.head(rows)

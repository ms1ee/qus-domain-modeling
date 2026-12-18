"""Excel import, data metadata parsing and preview."""
import datetime as _dt
import os
import re
import warnings

import pandas as pd
from pandas.api.types import (is_bool_dtype, is_datetime64_any_dtype,
                              is_numeric_dtype)

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def validate_excel_path(path):
    """Check that the path points to an existing .xlsx/.xls file."""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError("文件不存在，请检查路径是否正确。")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheet_names(path):
    """Return the list of worksheet names in the workbook."""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise ImportError(
            "读取该 Excel 文件所需的解析引擎不可用"
            "（.xls 格式需要安装 xlrd，.xlsx 需要 openpyxl）。") from exc


def read_sheets(path, sheet_names=None):
    """Read the given worksheets (all worksheets when ``sheet_names`` is None)."""
    available = list_sheet_names(path)
    targets = list(available) if sheet_names is None else list(sheet_names)
    if not targets:
        raise ValueError("未选择任何工作表")
    unknown = [s for s in targets if s not in available]
    if unknown:
        raise ValueError(f"工作表不存在：{'、'.join(unknown)}")
    return {name: pd.read_excel(path, sheet_name=name) for name in targets}


def classify_column(series):
    """Return the data type label: 数值型 / 文本型 / 日期型."""
    if is_bool_dtype(series):
        return "文本型"
    if is_numeric_dtype(series):
        return "数值型"
    if is_datetime64_any_dtype(series):
        return "日期型"
    values = series.dropna()
    if values.empty:
        return "文本型"
    if all(isinstance(v, (_dt.date, _dt.datetime, pd.Timestamp)) for v in values):
        return "日期型"
    if all(isinstance(v, str) for v in values):
        # Pure digit strings are treated as text, not dates.
        if all(re.fullmatch(r"\s*\d+\s*", v) for v in values):
            return "文本型"
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                parsed = pd.to_datetime(values, errors="coerce")
            if parsed.notna().all():
                return "日期型"
        except (ValueError, TypeError):
            pass
    return "文本型"


def build_metadata(df):
    """Build the metadata table: field name, data type, missing ratio, distinct count."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing_ratio = float(series.isna().sum()) / total if total else 0.0
        rows.append({
            "字段名": str(col),
            "数据类型": classify_column(series),
            "缺失比例": round(missing_ratio, 4),
            "唯一值数量": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失比例", "唯一值数量"])


def preview_data(df, n=10):
    """Return the first ``n`` rows of the data."""
    if n < 1:
        raise ValueError("预览行数必须为正整数")
    return df.head(n)

"""Excel import, metadata parsing and data preview helpers."""
import datetime
import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_NUMERICAL = "numerical"
TYPE_DATE = "date"
TYPE_TEXT = "text"
TYPE_LABELS = {
    TYPE_NUMERICAL: "数值型",
    TYPE_DATE: "日期型",
    TYPE_TEXT: "文本型",
}


def is_supported_file(path):
    """Return True if path points to an existing .xlsx/.xls file."""
    return bool(path) and os.path.isfile(path) and path.lower().endswith(SUPPORTED_EXTENSIONS)


def list_sheet_names(path):
    """Return the list of worksheet names contained in an Excel file."""
    try:
        excel = pd.ExcelFile(path)
    except Exception as exc:
        raise ValueError(f"无法读取Excel文件：{exc}") from exc
    try:
        return list(excel.sheet_names)
    finally:
        excel.close()


def read_workbook(path, sheet_names=None):
    """Read the selected worksheets (all worksheets when sheet_names is None).

    Returns a dict mapping worksheet name -> DataFrame.
    """
    available = list_sheet_names(path)
    targets = available if sheet_names is None else list(sheet_names)
    if not targets:
        raise ValueError("未选择任何工作表。")
    result = {}
    for name in targets:
        if name not in available:
            raise ValueError(f"工作表 '{name}' 不存在。")
        try:
            result[name] = pd.read_excel(path, sheet_name=name)
        except Exception as exc:
            raise ValueError(f"读取工作表 '{name}' 失败：{exc}") from exc
    return result


def classify_field(series):
    """Classify a field as numerical, date or text."""
    if pd.api.types.is_bool_dtype(series) or pd.api.types.is_numeric_dtype(series):
        return TYPE_NUMERICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return TYPE_DATE
    values = series.dropna()
    if values.empty:
        return TYPE_TEXT
    if values.map(lambda v: isinstance(v, (datetime.date, datetime.datetime, pd.Timestamp))).all():
        return TYPE_DATE
    texts = values.astype(str).str.strip()
    if texts.str.fullmatch(r"\d+(\.\d+)?").all():
        return TYPE_TEXT
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(texts, errors="coerce")
    if parsed.notna().all():
        return TYPE_DATE
    return TYPE_TEXT


def column_metadata(df):
    """Return a DataFrame describing each field: name, dtype, type, missing info."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段": col,
            "存储类型": str(series.dtype),
            "数据类别": TYPE_LABELS[classify_field(series)],
            "缺失数": missing,
            "缺失比例": f"{missing / total:.2%}" if total else "0.00%",
            "唯一值数": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(rows)


def preview(df, rows=10):
    """Return the first `rows` rows of df."""
    if rows < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(rows)

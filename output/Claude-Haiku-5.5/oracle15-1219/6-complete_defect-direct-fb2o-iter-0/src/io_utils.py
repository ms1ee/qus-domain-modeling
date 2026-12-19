"""Excel import, metadata parsing and data preview helpers."""

import warnings
from typing import Dict, List

import pandas as pd
from pandas.api import types as ptypes

TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


def _engine_for(path: str) -> str:
    return "openpyxl" if path.lower().endswith(".xlsx") else "xlrd"


def list_sheet_names(path: str) -> List[str]:
    """Return all worksheet names of an Excel file."""
    with pd.ExcelFile(path, engine=_engine_for(path)) as xls:
        return [str(name) for name in xls.sheet_names]


def read_sheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """Read the given worksheets into a dict {sheet name: DataFrame}."""
    result: Dict[str, pd.DataFrame] = {}
    with pd.ExcelFile(path, engine=_engine_for(path)) as xls:
        for name in sheet_names:
            result[name] = pd.read_excel(xls, sheet_name=name)
    return result


def infer_column_type(series: pd.Series) -> str:
    """Classify a column as 'numerical', 'date' or 'categorical'."""
    if ptypes.is_bool_dtype(series):
        return "categorical"
    if ptypes.is_datetime64_any_dtype(series):
        return "date"
    if ptypes.is_numeric_dtype(series):
        return "numerical"
    sample = series.dropna().head(100)
    if sample.empty:
        return "categorical"
    if pd.to_numeric(sample, errors="coerce").notna().all():
        return "numerical"
    as_text = sample.astype(str).str.strip()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            pd.to_datetime(as_text, errors="raise")
        return "date"
    except (ValueError, TypeError, OverflowError):
        return "categorical"


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Field names, inferred data types and missing-value proportions."""
    total = len(df)
    rows = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        rows.append({
            "字段名": str(column),
            "数据类型": TYPE_LABELS[infer_column_type(df[column])],
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例": f"{missing / total:.2%}" if total else "0.00%",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空数", "缺失数", "缺失比例"])


def preview(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """Return the first n rows of the data."""
    return df.head(max(0, n))

"""Field metadata: data type inference, missing rates and data preview."""
import warnings

import pandas as pd
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype, is_numeric_dtype

NUMERIC = "数值型"
CATEGORICAL = "分类型"
DATE = "日期型"


def is_numeric_column(series: pd.Series) -> bool:
    """True if the series holds numbers (numeric dtype, or object values all convertible to numbers)."""
    if is_bool_dtype(series) or is_datetime64_any_dtype(series):
        return False
    if is_numeric_dtype(series):
        return True
    non_null = series.dropna()
    if non_null.empty:
        return False
    numeric = pd.to_numeric(non_null, errors="coerce")
    return bool(numeric.notna().all())


def _is_date_column(series: pd.Series) -> bool:
    if is_datetime64_any_dtype(series):
        return True
    non_null = series.dropna()
    if non_null.empty or is_numeric_dtype(series):
        return False
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(non_null.astype(str), errors="coerce")
        except (ValueError, TypeError, OverflowError):
            return False
    return bool(parsed.notna().mean() >= 0.9)


def infer_data_type(series: pd.Series) -> str:
    """Return one of '数值型', '分类型', '日期型'."""
    if is_datetime64_any_dtype(series):
        return DATE
    if is_numeric_column(series):
        return NUMERIC
    if _is_date_column(series):
        return DATE
    return CATEGORICAL


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Field name, inferred data type and missing rate for every column."""
    total = len(df)
    rows = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        rows.append({
            "字段名": column,
            "数据类型": infer_data_type(df[column]),
            "缺失率": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失率"])


def preview(df: pd.DataFrame, rows: int = 5) -> pd.DataFrame:
    """Return the first `rows` records of the dataset."""
    return df.head(rows)

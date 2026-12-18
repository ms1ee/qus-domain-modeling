"""Excel import, worksheet discovery, field type classification, metadata and preview."""
from __future__ import annotations

import os
import re
import warnings

import pandas as pd

from src.models import DataFile, Worksheet

NUMERIC_TYPE = "数值"
TEXT_TYPE = "文本"
DATE_TYPE = "日期"
CATEGORICAL_MAX_DISTINCT = 10
DEFAULT_PREVIEW_ROWS = 10
SUPPORTED_FORMATS = ("xlsx", "xls")
NUMERIC_RATIO_THRESHOLD = 0.5
MISSING_MARKERS = {"", "na", "n/a", "null", "none", "nan", "-", "--", "?",
                   "缺失", "未知", "无", "空"}
_NUMERIC_NOISE = re.compile(r"[,\s，¥$€£]")


def _engine_for(fmt: str) -> str:
    return "openpyxl" if fmt == "xlsx" else "xlrd"


def _is_missing_marker(value) -> bool:
    return isinstance(value, str) and value.strip().lower() in MISSING_MARKERS


def _clean_numeric_text(value):
    """Convert numeric text such as '1,200', '$12', ' 3 ', '5%' to a float-parsable value."""
    if not isinstance(value, str):
        return value
    text = _NUMERIC_NOISE.sub("", value.strip())
    if text.endswith("%"):
        text = text[:-1]
        try:
            return float(text) / 100.0
        except ValueError:
            return value
    return text


def to_numeric_lenient(series: pd.Series) -> pd.Series:
    """Numeric coercion that also understands numbers stored as formatted text."""
    if series.dtype == object:
        cleaned = series.map(_clean_numeric_text)
        return pd.to_numeric(cleaned, errors="coerce")
    return pd.to_numeric(series, errors="coerce")


def open_excel_file(path: str) -> DataFile:
    """Open an .xlsx/.xls file and identify its worksheets (no data is loaded)."""
    cleaned = path.strip().strip('"').strip("'")
    abs_path = os.path.abspath(cleaned)
    if not os.path.isfile(abs_path):
        raise FileNotFoundError(f"文件不存在：{abs_path}")
    fmt = os.path.splitext(abs_path)[1].lower().lstrip(".")
    if fmt not in SUPPORTED_FORMATS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    try:
        with pd.ExcelFile(abs_path, engine=_engine_for(fmt)) as workbook:
            names = list(workbook.sheet_names)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库。") from exc
    except Exception as exc:
        raise ValueError(f"无法打开 Excel 文件：{exc}") from exc
    if not names:
        raise ValueError("该文件中没有任何工作表。")
    worksheets = [Worksheet(name=str(n), index=i) for i, n in enumerate(names)]
    return DataFile(file_path=abs_path, file_name=os.path.basename(abs_path),
                    format=fmt, worksheets=worksheets)


def read_worksheet(data_file: DataFile, sheet_name: str) -> pd.DataFrame:
    """Read one worksheet into a DataFrame. Common missing-value markers become NaN."""
    try:
        df = pd.read_excel(data_file.file_path, sheet_name=sheet_name,
                           engine=_engine_for(data_file.format))
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库。") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表 '{sheet_name}' 失败：{exc}") from exc
    df.columns = [str(c) for c in df.columns]
    df = df.dropna(how="all").reset_index(drop=True)
    for col in df.columns:
        if df[col].dtype == object:
            df[col] = df[col].mask(df[col].map(_is_missing_marker))
    return df


def _looks_like_date(series: pd.Series) -> bool:
    sample = series.dropna().astype(str).str.strip().head(100)
    if sample.empty:
        return False
    if sample.str.fullmatch(r"[-+]?\d+(\.\d+)?").all():
        return False
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    return bool(parsed.notna().mean() >= 0.9)


def classify_column(series: pd.Series) -> str:
    """Return NUMERIC_TYPE, DATE_TYPE or TEXT_TYPE for a field.

    Missing-value markers are ignored. A field is numerical when at least
    NUMERIC_RATIO_THRESHOLD of its non-missing values parse as numbers
    (formatted numeric text such as '1,200' or '5%' counts as numeric).
    """
    if pd.api.types.is_bool_dtype(series):
        return TEXT_TYPE
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE_TYPE
    if pd.api.types.is_numeric_dtype(series):
        return NUMERIC_TYPE
    non_null = series.dropna()
    if non_null.dtype == object:
        non_null = non_null[~non_null.map(_is_missing_marker)]
    if non_null.empty:
        return TEXT_TYPE
    numeric = to_numeric_lenient(non_null)
    if numeric.notna().mean() >= NUMERIC_RATIO_THRESHOLD:
        return NUMERIC_TYPE
    if _looks_like_date(non_null):
        return DATE_TYPE
    return TEXT_TYPE


def build_field_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Field name, data type, distinct count, categorical flag and missing ratio per field."""
    rows = []
    for col in df.columns:
        series = df[col]
        dtype_label = classify_column(series)
        distinct = int(series.nunique(dropna=True))
        is_cat = dtype_label == NUMERIC_TYPE and distinct <= CATEGORICAL_MAX_DISTINCT
        missing_ratio = round(float(series.isna().mean()), 4) if len(series) else 0.0
        rows.append({
            "字段名": str(col),
            "数据类型": dtype_label,
            "唯一值数量": distinct,
            "是否分类字段": "是" if is_cat else "否",
            "缺失比例": missing_ratio,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "唯一值数量", "是否分类字段", "缺失比例"])


def record_missing_summary(df: pd.DataFrame) -> dict:
    """Missing statistics by record dimension."""
    total = int(len(df))
    with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    ratio = with_missing / total if total else 0.0
    return {"total": total, "with_missing": with_missing, "ratio": ratio}

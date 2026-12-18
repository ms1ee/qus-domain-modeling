"""Shared helpers: data type inference, naming utilities and output directory handling."""
import os
import re
import warnings

import pandas as pd
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype, is_numeric_dtype

NUMERIC_TYPE = "数值型"
CATEGORICAL_TYPE = "分类型"
DATE_TYPE = "日期型"

OUTPUT_DIR = "output"

_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


def is_numeric_column(series: pd.Series) -> bool:
    """Return True if the column is numeric or consists entirely of numeric strings."""
    if is_bool_dtype(series):
        return False
    if is_numeric_dtype(series):
        return True
    if series.dtype == object:
        non_null = series.dropna()
        if non_null.empty:
            return False
        converted = pd.to_numeric(non_null, errors="coerce")
        return bool(converted.notna().all())
    return False


def to_numeric_series(series: pd.Series) -> pd.Series:
    """Coerce a series to numeric values; invalid entries become NaN."""
    return pd.to_numeric(series, errors="coerce")


def infer_data_type(series: pd.Series) -> str:
    """Infer the business data type: 数值型 / 分类型 / 日期型."""
    if is_datetime64_any_dtype(series):
        return DATE_TYPE
    if is_numeric_column(series):
        return NUMERIC_TYPE
    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL_TYPE
    if series.dtype == object:
        sample = non_null.astype(str)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
        if parsed.notna().mean() >= 0.9:
            return DATE_TYPE
    return CATEGORICAL_TYPE


def unique_name(existing, base: str) -> str:
    """Return a name not present in `existing`, adding a numeric suffix if needed."""
    name = base
    index = 2
    while name in existing:
        name = f"{base}_{index}"
        index += 1
    return name


def sanitize_sheet_name(name, used: set) -> str:
    """Convert a value into a legal, unique Excel worksheet name (max 31 chars)."""
    cleaned = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not cleaned:
        cleaned = "Sheet"
    cleaned = cleaned[:31]
    candidate = cleaned
    index = 2
    lowered_used = {item.lower() for item in used}
    while candidate.lower() in lowered_used:
        suffix = f"_{index}"
        candidate = cleaned[: 31 - len(suffix)] + suffix
        index += 1
        lowered_used = {item.lower() for item in used}
    used.add(candidate)
    return candidate


def sanitize_file_name(name: str) -> str:
    """Replace characters that are illegal in file names."""
    cleaned = _INVALID_FILE_CHARS.sub("_", str(name)).strip("_")
    return cleaned or "output"


def ensure_output_dir() -> str:
    """Create the output directory if necessary and return its path."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    return OUTPUT_DIR

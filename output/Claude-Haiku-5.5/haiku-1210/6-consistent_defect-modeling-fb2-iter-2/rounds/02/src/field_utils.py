"""Field-level type inference and metadata helpers shared by the whole program."""
from __future__ import annotations

import warnings
from datetime import date, datetime

import numpy as np
import pandas as pd

DATA_NUMERICAL = "numerical"
DATA_TEXT = "text"
DATA_DATE = "date"

STAT_NUMERICAL = "numerical"
STAT_CATEGORICAL = "categorical"

CATEGORICAL_MAX_DISTINCT = 10
_PANDAS_MAJOR = int(pd.__version__.split(".")[0])

# Text tokens that represent missing values in spreadsheets.
MISSING_TOKENS = frozenset({"", "na", "n/a", "nan", "null", "none", "-", "--", "#n/a", "#null!"})


def normalize_missing(series: pd.Series) -> pd.Series:
    """Replace textual missing-value tokens (e.g. 'N/A', '-', '') with NaN."""
    if (pd.api.types.is_numeric_dtype(series)
            or pd.api.types.is_bool_dtype(series)
            or pd.api.types.is_datetime64_any_dtype(series)):
        return series

    def _clean(value):
        if isinstance(value, str) and value.strip().lower() in MISSING_TOKENS:
            return np.nan
        return value

    return series.map(_clean)


def _is_date_object(value) -> bool:
    return isinstance(value, (datetime, date, pd.Timestamp))


def parse_dates(series: pd.Series) -> pd.Series:
    """Parse a series into datetimes; unparseable values become NaT."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if _PANDAS_MAJOR >= 2:
            return pd.to_datetime(series, errors="coerce", format="mixed")
        return pd.to_datetime(series, errors="coerce")


def infer_data_type(series: pd.Series) -> str:
    """Return 'numerical', 'text' or 'date' for a column."""
    series = normalize_missing(series)
    if pd.api.types.is_bool_dtype(series):
        return DATA_TEXT
    if pd.api.types.is_numeric_dtype(series):
        return DATA_NUMERICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATA_DATE
    values = series.dropna()
    if values.empty:
        return DATA_TEXT
    if values.map(_is_date_object).all():
        return DATA_DATE
    if pd.to_numeric(values, errors="coerce").notna().all():
        return DATA_NUMERICAL
    parsed = parse_dates(values.astype(str))
    if parsed.notna().mean() >= 0.9:
        return DATA_DATE
    return DATA_TEXT


def to_numeric_series(series: pd.Series) -> pd.Series:
    """Convert a series to float; missing tokens and non-convertible values become NaN."""
    series = normalize_missing(series)
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        return series.astype(float)
    return pd.to_numeric(series, errors="coerce").astype(float)


def is_categorical_field(series: pd.Series) -> bool:
    """A field is categorical when it is numerical with at most 10 distinct values."""
    series = normalize_missing(series)
    return (infer_data_type(series) == DATA_NUMERICAL
            and int(series.dropna().nunique()) <= CATEGORICAL_MAX_DISTINCT)


def resolve_stat_kind(series: pd.Series) -> str:
    """Numerical statistics apply to numerical fields with more than 10 distinct values."""
    series = normalize_missing(series)
    if (infer_data_type(series) == DATA_NUMERICAL
            and int(series.dropna().nunique()) > CATEGORICAL_MAX_DISTINCT):
        return STAT_NUMERICAL
    return STAT_CATEGORICAL


def describe_field(name: str, series: pd.Series) -> dict:
    """Build the metadata dictionary of one field."""
    series = normalize_missing(series)
    data_type = infer_data_type(series)
    distinct = int(series.dropna().nunique())
    return {
        "name": name,
        "dataType": data_type,
        "missingRatio": round(float(series.isna().mean()), 4),
        "distinctValueCount": distinct,
        "isCategorical": data_type == DATA_NUMERICAL and distinct <= CATEGORICAL_MAX_DISTINCT,
    }

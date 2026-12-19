"""Data formatting, missing value handling and cleaning utilities."""

import re
import warnings
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence

import pandas as pd

from src import config
from src.analysis import numeric_series


def _ensure_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


# ----------------------------------------------------------- missing values

def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Fill missing values of a column.

    method: "mean", "median", "mode", "zero", "ffill", "bfill" or "constant:<value>".
    Returns a new DataFrame.
    """
    _ensure_column(df, column)
    result = df.copy()
    series = result[column]
    if method in ("mean", "median"):
        values = numeric_series(result, column)
        if values.dropna().empty:
            raise ValueError("该字段没有可用于计算的数值，无法使用均值或中位数填充。")
        fill_value = values.mean() if method == "mean" else values.median()
        result[column] = values.fillna(fill_value)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有有效数据，无法计算众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    elif method.startswith("constant:"):
        result[column] = series.fillna(method[len("constant:"):])
    else:
        raise ValueError(f"不支持的填充方法: {method}")
    return result


def delete_missing_records(df: pd.DataFrame, columns: Optional[Sequence[str]] = None) -> pd.DataFrame:
    """Delete records with missing values in the given columns (all columns if None)."""
    subset = list(columns) if columns else None
    return df.dropna(subset=subset).reset_index(drop=True)


def delete_missing_fields(df: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Delete fields whose missing ratio is greater than the threshold (0-1)."""
    if not 0 <= threshold <= 1:
        raise ValueError("缺失率阈值必须在 0 到 1 之间。")
    ratio = df.isna().mean()
    drop_cols = ratio[ratio > threshold].index.tolist()
    return df.drop(columns=drop_cols)


def missing_statistics(df: pd.DataFrame) -> dict:
    """Missing value statistics by field and by record."""
    total = len(df)
    field_rows = []
    for col in df.columns:
        count = int(df[col].isna().sum())
        field_rows.append({
            "字段": str(col),
            "缺失数": count,
            "缺失率": count / total if total else 0.0,
        })
    row_missing = df.isna().sum(axis=1) if len(df.columns) else pd.Series(dtype=int)
    with_missing = int((row_missing > 0).sum()) if total else 0
    record_stats = {
        "总记录数": total,
        "含缺失值记录数": with_missing,
        "完整记录数": total - with_missing,
        "记录缺失率": (with_missing / total) if total else 0.0,
    }
    return {"fields": pd.DataFrame(field_rows), "records": record_stats}


# ------------------------------------------------------------ format helpers

def load_mapping_table(path: str) -> Dict[str, str]:
    """Load a key-value mapping table (first column source, second column target)."""
    lower = path.lower()
    if lower.endswith(".csv"):
        table = pd.read_csv(path, dtype=str)
    elif lower.endswith((".xlsx", ".xls")):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 CSV 或 Excel 文件。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（源值、目标值）。")
    table = table.iloc[:, :2].dropna()
    mapping = {str(s).strip(): str(t).strip()
               for s, t in zip(table.iloc[:, 0], table.iloc[:, 1])}
    if not mapping:
        raise ValueError("映射表中没有有效的键值对。")
    return mapping


def apply_mapping(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """Replace enumerated values using a key-value mapping."""
    _ensure_column(df, column)
    result = df.copy()

    def _map(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result[column] = result[column].map(_map)
    return result


def format_numbers(df: pd.DataFrame, columns: Sequence[str], decimal_places: int = 2,
                   number_format: str = "decimal") -> pd.DataFrame:
    """Format numerical columns as decimal, percentage or scientific notation."""
    if decimal_places < 0:
        raise ValueError("小数位数不能为负数。")
    result = df.copy()
    for col in columns:
        _ensure_column(result, col)
        values = numeric_series(result, col)
        original = result[col]
        if number_format == "decimal":
            formatted = values.round(decimal_places)
        elif number_format == "percent":
            formatted = values.map(
                lambda v: f"{v * 100:.{decimal_places}f}%" if pd.notna(v) else None)
        elif number_format == "scientific":
            formatted = values.map(
                lambda v: f"{v:.{decimal_places}e}" if pd.notna(v) else None)
        else:
            raise ValueError("不支持的数值格式。")
        result[col] = formatted.where(values.notna(), original)
    return result


def standardize_dates(df: pd.DataFrame, columns: Sequence[str],
                      date_format: str = "%Y-%m-%d") -> pd.DataFrame:
    """Standardize date columns to the given strftime format. Unparseable values are kept."""
    result = df.copy()
    for col in columns:
        _ensure_column(result, col)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(result[col], errors="coerce")
        text = parsed.dt.strftime(date_format)
        result[col] = text.where(parsed.notna(), result[col].astype(object))
    return result


_SPECIAL_CHARS = re.compile(r"[^0-9A-Za-z_\u4e00-\u9fff\s]")


def process_strings(df: pd.DataFrame, columns: Sequence[str], mode: str) -> pd.DataFrame:
    """Apply a string processing mode to text columns."""
    funcs: Dict[str, Callable[[str], str]] = {
        "upper": lambda s: s.upper(),
        "lower": lambda s: s.lower(),
        "title": lambda s: s.title(),
        "strip": lambda s: s.strip(),
        "remove_spaces": lambda s: re.sub(r"\s+", "", s),
        "filter_special": lambda s: _SPECIAL_CHARS.sub("", s),
    }
    if mode not in funcs:
        raise ValueError("不支持的字符串处理方式。")
    func = funcs[mode]
    result = df.copy()
    for col in columns:
        _ensure_column(result, col)
        result[col] = result[col].map(lambda v: func(v) if isinstance(v, str) else v)
    return result


@dataclass
class FormattingRule:
    """Formatting rules that can be applied during export."""

    decimal_places: Optional[int] = None
    number_format: Optional[str] = None
    date_format: Optional[str] = None
    string_processing_mode: Optional[str] = None
    numeric_columns: List[str] = field(default_factory=list)
    date_columns: List[str] = field(default_factory=list)
    string_columns: List[str] = field(default_factory=list)

    def is_empty(self) -> bool:
        return not (self.number_format or self.date_format or self.string_processing_mode)

    def apply(self, df: pd.DataFrame) -> pd.DataFrame:
        result = df.copy()
        numeric = [c for c in self.numeric_columns if c in result.columns]
        if self.number_format and numeric:
            places = self.decimal_places if self.decimal_places is not None \
                else config.DEFAULT_DECIMAL_PLACES
            result = format_numbers(result, numeric, places, self.number_format)
        dates = [c for c in self.date_columns if c in result.columns]
        if self.date_format and dates:
            result = standardize_dates(result, dates, self.date_format)
        strings = [c for c in self.string_columns if c in result.columns]
        if self.string_processing_mode and strings:
            result = process_strings(result, strings, self.string_processing_mode)
        return result

    def to_dict(self) -> dict:
        return {
            "decimal_places": self.decimal_places,
            "number_format": self.number_format,
            "date_format": self.date_format,
            "string_processing_mode": self.string_processing_mode,
            "numeric_columns": list(self.numeric_columns),
            "date_columns": list(self.date_columns),
            "string_columns": list(self.string_columns),
        }

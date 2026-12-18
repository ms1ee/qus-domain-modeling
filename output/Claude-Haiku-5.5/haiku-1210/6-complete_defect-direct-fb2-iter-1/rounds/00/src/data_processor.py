"""Data format operations and cleaning helpers.

Includes missing-value handling, row/column transformation, enumeration
replacement, numeric/date/string formatting and export format rules.
"""
import os
import re
import warnings
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero")
NUMERIC_FORMAT_MODES = ("fixed", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
QUOTE_MODES = ("none", "single", "double")


def check_column(df: pd.DataFrame, column: str) -> None:
    """Raise ValueError if the column does not exist."""
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")


def check_columns(df: pd.DataFrame, columns: Iterable[str]) -> None:
    for column in columns:
        check_column(df, column)


def is_numeric_series(series: pd.Series) -> bool:
    """True for numeric (non-boolean) series."""
    return is_numeric_dtype(series) and not is_bool_dtype(series)


def to_text(value: Any) -> str:
    """Convert a cell value to text, dropping '.0' for integer-valued floats."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df, column, method):
    """Fill missing values of one column.

    method: 'mean', 'median', 'mode', 'ffill', 'bfill' or 'zero'.
    Returns a new DataFrame; the input is not modified.
    """
    check_column(df, column)
    key = str(method).strip().lower()
    if key not in FILL_METHODS:
        raise ValueError(f"不支持的填充方式: {method}，可选: {', '.join(FILL_METHODS)}")
    result = df.copy()
    series = result[column]
    if key in ("mean", "median") and not is_numeric_series(series):
        raise ValueError(f"字段 '{column}' 不是数值型，无法使用 {key} 填充。")
    if key == "mean":
        result[column] = series.fillna(series.mean())
    elif key == "median":
        result[column] = series.fillna(series.median())
    elif key == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError(f"字段 '{column}' 没有非空值，无法使用众数填充。")
        result[column] = series.fillna(modes.iloc[0])
    elif key == "ffill":
        result[column] = series.ffill()
    elif key == "bfill":
        result[column] = series.bfill()
    else:  # zero
        result[column] = series.fillna(0)
    return result


def delete_missing_rows(df: pd.DataFrame, columns: Optional[Sequence[str]] = None) -> pd.DataFrame:
    """Delete records with missing values in the given columns (all columns if None)."""
    if columns:
        check_columns(df, columns)
        return df.dropna(subset=list(columns)).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


def missing_statistics(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Return (field-level, record-level) missing statistics."""
    total = len(df)
    field_rows = []
    for col in df.columns:
        n = int(df[col].isna().sum())
        field_rows.append({
            "字段名": col,
            "缺失数量": n,
            "缺失比例": round(n / total, 4) if total else 0.0,
        })
    field_df = pd.DataFrame(field_rows, columns=["字段名", "缺失数量", "缺失比例"])

    per_row = df.isna().sum(axis=1)
    record_rows = []
    for k in range(df.shape[1] + 1):
        count = int((per_row == k).sum())
        record_rows.append({
            "缺失字段数": k,
            "记录数": count,
            "占比": round(count / total, 4) if total else 0.0,
        })
    record_df = pd.DataFrame(record_rows, columns=["缺失字段数", "记录数", "占比"])
    return field_df, record_df


# ---------------------------------------------------------------------------
# Row / column transformation
# ---------------------------------------------------------------------------

def _combine(text: str, prefix: str, connector: str, suffix: str) -> str:
    return f"{prefix}{connector}{text}{suffix}"


def _apply_quote(text: str, quote_mode: str) -> str:
    if quote_mode == "single":
        return f"'{text}'"
    if quote_mode == "double":
        return f'"{text}"'
    return text


def row_to_column(df, key_column, value_column, delimiter=",", connector="", prefix="", suffix=""):
    """Row-to-column conversion.

    Records sharing the same key are aggregated into one row. The value column's
    entries are formatted as prefix + connector + value + suffix and joined with
    the delimiter. Returns a DataFrame with columns [key_column, value_column].
    """
    check_column(df, key_column)
    check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("关键字段与值字段不能相同。")
    if delimiter is None:
        delimiter = ","
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        items = []
        for value in group[value_column]:
            if pd.isna(value):
                continue
            items.append(_combine(to_text(value), prefix, connector, suffix))
        rows.append({key_column: key, value_column: delimiter.join(items)})
    return pd.DataFrame(rows, columns=[key_column, value_column])


def column_to_row(df, id_columns, value_columns, quote_mode="none", prefix="", suffix="",
                  connector="", field_name="字段", value_name="值"):
    """Column-to-row conversion in row-by-row mode.

    For every record, each selected value column produces one output row that
    keeps the identifier columns, the field name and the (optionally quoted,
    prefixed and suffixed) value. quote_mode: 'none', 'single' or 'double'.
    """
    check_columns(df, id_columns)
    check_columns(df, value_columns)
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记方式: {quote_mode}")
    if not value_columns:
        raise ValueError("至少需要选择一个需要转为行的字段。")
    columns = list(id_columns) + [field_name, value_name]
    records = []
    for _, row in df.iterrows():
        base = {c: row[c] for c in id_columns}
        for col in value_columns:
            value = row[col]
            if pd.isna(value):
                text = value
            else:
                text = _combine(_apply_quote(to_text(value), quote_mode), prefix, connector, suffix)
            record = dict(base)
            record[field_name] = col
            record[value_name] = text
            records.append(record)
    return pd.DataFrame(records, columns=columns)


# ---------------------------------------------------------------------------
# Enumeration replacement
# ---------------------------------------------------------------------------

def load_mapping_file(path: str) -> Dict[str, str]:
    """Load a key-value mapping table (first column: original, second: new)."""
    cleaned = path.strip().strip('"').strip("'")
    if not cleaned or not os.path.isfile(cleaned):
        raise ValueError(f"映射文件不存在: {cleaned}")
    ext = os.path.splitext(cleaned)[1].lower()
    try:
        if ext == ".csv":
            try:
                table = pd.read_csv(cleaned, dtype=str, encoding="utf-8-sig")
            except UnicodeDecodeError:
                table = pd.read_csv(cleaned, dtype=str, encoding="gbk")
        elif ext in (".xlsx", ".xls"):
            engine = "openpyxl" if ext == ".xlsx" else None
            table = pd.read_excel(cleaned, dtype=str, engine=engine)
        else:
            raise ValueError("映射文件仅支持 .csv、.xlsx 或 .xls 格式。")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"无法读取映射文件: {exc}") from exc
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列：第一列为原值，第二列为新值。")
    mapping: Dict[str, str] = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射文件中没有有效的映射记录。")
    return mapping


def replace_enum(df, column, mapping):
    """Replace enumerated values of a column using a key-value mapping."""
    check_column(df, column)
    normalized = {str(k).strip(): v for k, v in mapping.items()}
    result = df.copy()

    def _replace(value):
        if pd.isna(value):
            return value
        return normalized.get(to_text(value).strip(), value)

    result[column] = result[column].map(_replace)
    return result


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

def format_numeric(df, columns, decimals=2, mode="fixed"):
    """Format numeric columns.

    mode 'fixed' rounds to `decimals` places (stays numeric);
    'percent' returns strings such as '12.34%';
    'scientific' returns strings such as '1.23e+04'.
    """
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError(f"不支持的数值格式化方式: {mode}")
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为非负整数。")
    check_columns(df, columns)
    result = df.copy()
    for col in columns:
        series = result[col]
        if not is_numeric_series(series):
            raise ValueError(f"字段 '{col}' 不是数值型，无法进行数值格式化。")
        if mode == "fixed":
            result[col] = series.round(decimals)
        elif mode == "percent":
            result[col] = series.map(
                lambda v: v if pd.isna(v) else f"{v * 100:.{decimals}f}%")
        else:
            result[col] = series.map(
                lambda v: v if pd.isna(v) else f"{v:.{decimals}e}")
    return result


def standardize_dates(df, columns, date_format="%Y-%m-%d"):
    """Standardize date columns to the given format; unparseable values are kept."""
    try:
        datetime(2000, 1, 1).strftime(date_format)
    except ValueError as exc:
        raise ValueError(f"无效的日期格式: {date_format}") from exc
    check_columns(df, columns)
    result = df.copy()
    for col in columns:
        series = result[col]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(series, errors="coerce")
        formatted = parsed.dt.strftime(date_format)
        result[col] = formatted.where(parsed.notna(), series)
    return result


def _transform_text(text: str, mode: str) -> str:
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "strip":
        return text.strip()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", text)
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", text)  # filter_special


def process_strings(df, columns, mode):
    """Apply a string processing mode to text values of the given columns."""
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式: {mode}")
    check_columns(df, columns)
    result = df.copy()
    for col in columns:
        result[col] = result[col].map(
            lambda v: _transform_text(v, mode) if isinstance(v, str) else v)
    return result


def apply_format_rules(df, rules: Optional[Iterable[dict]]):
    """Apply a sequence of configured formatting rules.

    Each rule is a dict with a 'type' key:
      {'type': 'numeric', 'columns': [...], 'decimals': int, 'mode': str}
      {'type': 'date', 'columns': [...], 'format': str}
      {'type': 'string', 'columns': [...], 'mode': str}
      {'type': 'enum', 'column': str, 'mapping': dict}
    """
    result = df.copy()
    for rule in rules or []:
        kind = rule.get("type")
        if kind == "numeric":
            result = format_numeric(result, rule["columns"],
                                    rule.get("decimals", 2), rule.get("mode", "fixed"))
        elif kind == "date":
            result = standardize_dates(result, rule["columns"], rule.get("format", "%Y-%m-%d"))
        elif kind == "string":
            result = process_strings(result, rule["columns"], rule["mode"])
        elif kind == "enum":
            result = replace_enum(result, rule["column"], rule["mapping"])
        else:
            raise ValueError(f"未知的格式化规则类型: {kind}")
    return result

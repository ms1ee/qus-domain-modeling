"""Data format operations, missing value handling, outlier processing and formatting rules."""

import os
import re
import warnings
from dataclasses import dataclass, field
from typing import Any, Dict, List

import pandas as pd

NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODES = ("none", "upper", "lower", "title", "remove_spaces", "remove_special")
TEXT_MARK_MODES = ("none", "single", "double")
OUTLIER_MODES = ("mark", "clip", "nan", "remove")


def _ensure_column(df: pd.DataFrame, column: Any) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _ensure_numeric(df: pd.DataFrame, column: Any) -> None:
    _ensure_column(df, column)
    if not pd.api.types.is_numeric_dtype(df[column]) or pd.api.types.is_bool_dtype(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段")


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Fill missing values of one column.

    method: 'mean', 'median', 'mode', 'ffill', 'bfill'; any other string is used
    as a constant fill value (converted to float for numeric columns).
    """
    _ensure_column(df, column)
    result = df.copy()
    series = result[column]
    method_text = str(method).strip()
    lowered = method_text.lower()

    if lowered in ("mean", "median"):
        if not pd.api.types.is_numeric_dtype(series):
            raise ValueError("均值/中位数填充仅适用于数值字段")
        value = series.mean() if lowered == "mean" else series.median()
        if pd.isna(value):
            raise ValueError("字段没有可用的有效数值用于计算填充值")
        result[column] = series.fillna(value)
    elif lowered == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("字段没有可用的众数用于填充")
        result[column] = series.fillna(modes.iloc[0])
    elif lowered == "ffill":
        result[column] = series.ffill()
    elif lowered == "bfill":
        result[column] = series.bfill()
    else:
        if not method_text:
            raise ValueError("填充值不能为空")
        if pd.api.types.is_numeric_dtype(series):
            try:
                value = float(method_text)
            except ValueError as exc:
                raise ValueError("数值字段的填充值必须为数字") from exc
        else:
            value = method_text
        result[column] = series.fillna(value)
    return result


def missing_statistics(df: pd.DataFrame) -> dict:
    """Missing value statistics by field and by record."""
    total = len(df)
    counts = df.isna().sum()
    by_field = pd.DataFrame({
        "字段": [str(c) for c in df.columns],
        "缺失数量": [int(counts.iloc[i]) for i in range(len(df.columns))],
    })
    by_field["缺失比例"] = by_field["缺失数量"] / total if total else 0.0
    rows_with_missing = int((df.isna().sum(axis=1) > 0).sum())
    return {
        "total_rows": total,
        "by_field": by_field,
        "rows_with_missing": rows_with_missing,
        "complete_rows": total - rows_with_missing,
        "row_missing_proportion": (rows_with_missing / total) if total else 0.0,
    }


def delete_missing_rows(df: pd.DataFrame, columns: List[Any] = None) -> pd.DataFrame:
    """Delete records containing missing values (optionally only checking given columns)."""
    if columns:
        for column in columns:
            _ensure_column(df, column)
        return df.dropna(subset=list(columns)).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


def delete_missing_columns(df: pd.DataFrame, ratio_threshold: float) -> pd.DataFrame:
    """Delete fields whose missing proportion is greater than ratio_threshold (0-1)."""
    if not 0 <= ratio_threshold <= 1:
        raise ValueError("缺失比例阈值应在 0 到 1 之间")
    ratios = df.isna().mean()
    to_drop = list(ratios[ratios > ratio_threshold].index)
    return df.drop(columns=to_drop)


# ---------------------------------------------------------------------------
# Outliers and normalization
# ---------------------------------------------------------------------------

def handle_outliers(df: pd.DataFrame, column: str, lower: float, upper: float, mode: str) -> pd.DataFrame:
    """Handle outliers outside [lower, upper].

    mode: 'mark' (add boolean marker column), 'clip' (replace with bounds),
    'nan' (replace with missing value), 'remove' (delete outlier records).
    """
    _ensure_numeric(df, column)
    if mode not in OUTLIER_MODES:
        raise ValueError("无效的异常值处理方式")
    values = df[column]
    outlier_mask = (values < lower) | (values > upper)
    result = df.copy()
    if mode == "mark":
        result[f"{column}_是否异常"] = outlier_mask.astype(bool)
    elif mode == "clip":
        result[column] = values.clip(lower=lower, upper=upper)
    elif mode == "nan":
        result.loc[outlier_mask, column] = float("nan")
    else:
        result = result.loc[~outlier_mask].reset_index(drop=True)
    return result


def zscore_normalize(df: pd.DataFrame, column: str, new_column: str = None) -> pd.DataFrame:
    """Add a Z-score normalized column: (x - mean) / std."""
    _ensure_numeric(df, column)
    values = df[column].astype(float)
    std = values.std()
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为0或数据不足，无法进行Z-score标准化")
    result = df.copy()
    target = new_column if new_column else f"{column}_zscore"
    result[target] = (values - values.mean()) / std
    return result


# ---------------------------------------------------------------------------
# Row / column transformation
# ---------------------------------------------------------------------------

def apply_text_mark(value: Any, mode: str) -> str:
    """Wrap a value with single quotes, double quotes, or nothing."""
    if mode not in TEXT_MARK_MODES:
        raise ValueError("无效的文本标记方式")
    text = "" if pd.isna(value) else str(value)
    if mode == "single":
        return f"'{text}'"
    if mode == "double":
        return f'"{text}"'
    return text


def join_items(items: List[str], delimiter: str, connector: str, prefix: str, suffix: str) -> str:
    """Join items with delimiter; the connector is placed between each item and its delimiter."""
    last = len(items) - 1
    pieces = [item + (connector if index < last else "") for index, item in enumerate(items)]
    return f"{prefix}{delimiter.join(pieces)}{suffix}"


def transform_row_to_column(df: pd.DataFrame, key_column: str, value_column: str,
                            delimiter: str = ",", connector: str = "",
                            prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Aggregate values of value_column per key_column into one string per key."""
    _ensure_column(df, key_column)
    _ensure_column(df, value_column)
    if key_column == value_column:
        raise ValueError("关键字段与值字段不能相同")
    groups: Dict[Any, List[str]] = {}
    for key, value in zip(df[key_column], df[value_column]):
        if pd.isna(key) or pd.isna(value):
            continue
        groups.setdefault(key, []).append(str(value))
    rows = [
        {key_column: key, value_column: join_items(items, delimiter, connector, prefix, suffix)}
        for key, items in groups.items()
    ]
    return pd.DataFrame(rows, columns=[key_column, value_column])


def transform_column_to_row(df: pd.DataFrame, column: str, delimiter: str = ",",
                            connector: str = "", prefix: str = "", suffix: str = "",
                            text_mark_mode: str = "none", row_by_row: bool = False) -> pd.DataFrame:
    """Convert a column into text.

    row_by_row=False: all values are joined into one string (single row).
    row_by_row=True: each value becomes its own output row.
    """
    _ensure_column(df, column)
    if text_mark_mode not in TEXT_MARK_MODES:
        raise ValueError("无效的文本标记方式")
    values = [apply_text_mark(v, text_mark_mode) for v in df[column] if pd.notna(v)]
    if row_by_row:
        return pd.DataFrame({"结果": [f"{prefix}{item}{suffix}" for item in values]})
    if not values:
        raise ValueError("字段没有可用数据")
    return pd.DataFrame({"结果": [join_items(values, delimiter, connector, prefix, suffix)]})


# ---------------------------------------------------------------------------
# Enumerated value replacement
# ---------------------------------------------------------------------------

def load_mapping_file(path: str) -> Dict[str, str]:
    """Load a mapping table (first column: original value, second column: new value)."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在：{path}")
    extension = os.path.splitext(path)[1].lower()
    if extension == ".csv":
        table = pd.read_csv(path, dtype=str)
    elif extension in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 .csv、.xlsx 或 .xls 格式")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、新值）")
    mapping: Dict[str, str] = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old) or pd.isna(new):
            continue
        mapping[str(old).strip()] = str(new).strip()
    if not mapping:
        raise ValueError("映射文件中没有有效的映射关系")
    return mapping


def parse_mapping_text(text: str) -> Dict[str, str]:
    """Parse manual mapping text such as 'a=1;b=2'."""
    mapping: Dict[str, str] = {}
    for item in re.split(r"[;；]", text):
        if not item.strip():
            continue
        if "=" not in item:
            raise ValueError("映射格式错误，应为 原值=新值，多组用分号分隔")
        old, new = item.split("=", 1)
        if not old.strip():
            raise ValueError("原值不能为空")
        mapping[old.strip()] = new.strip()
    if not mapping:
        raise ValueError("映射关系不能为空")
    return mapping


def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """Replace enumerated values using a key-value mapping."""
    _ensure_column(df, column)
    result = df.copy()
    result[column] = result[column].map(
        lambda v: mapping.get(str(v).strip(), v) if pd.notna(v) else v
    )
    return result


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

def format_numeric_column(df: pd.DataFrame, column: str, decimal_places: int = 2,
                          number_format: str = "decimal") -> pd.DataFrame:
    """Format a numeric column as decimal, percentage or scientific notation."""
    _ensure_numeric(df, column)
    if not 0 <= decimal_places <= 10:
        raise ValueError("小数位数应在 0 到 10 之间")
    if number_format not in NUMBER_FORMATS:
        raise ValueError("无效的数值格式")
    result = df.copy()

    def _format(value):
        if pd.isna(value):
            return value
        number = float(value)
        if number_format == "decimal":
            return round(number, decimal_places)
        if number_format == "percent":
            return f"{number * 100:.{decimal_places}f}%"
        return f"{number:.{decimal_places}E}"

    result[column] = result[column].map(_format)
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "%Y-%m-%d") -> pd.DataFrame:
    """Parse dates in a column and output them in the given format.

    Values that cannot be parsed are kept unchanged.
    """
    _ensure_column(df, column)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    formatted: List[Any] = []
    for original, value in zip(df[column], parsed):
        if pd.isna(value):
            formatted.append(original)
        else:
            formatted.append(value.strftime(date_format))
    result = df.copy()
    result[column] = pd.Series(formatted, index=df.index, dtype=object)
    return result


def _apply_string_mode(text: str, mode: str) -> str:
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", text)
    if mode == "remove_special":
        return re.sub(r"[^\w\s]", "", text)
    return text


def process_strings(df: pd.DataFrame, columns: List[Any], mode: str) -> pd.DataFrame:
    """Apply a string processing mode to the given columns."""
    if mode not in STRING_MODES or mode == "none":
        raise ValueError("无效的字符串处理方式")
    result = df.copy()
    for column in columns:
        _ensure_column(result, column)
        result[column] = result[column].map(
            lambda v: _apply_string_mode(str(v), mode) if pd.notna(v) else v
        )
    return result


@dataclass
class FormattingRule:
    """Formatting configuration applied to data (immediately or during export)."""
    decimal_places: int = 2
    number_format: str = "decimal"
    date_format: str = "%Y-%m-%d"
    string_processing_mode: str = "none"
    numeric_columns: list = field(default_factory=list)
    date_columns: list = field(default_factory=list)
    string_columns: list = field(default_factory=list)
    enum_mappings: dict = field(default_factory=dict)
    mapping_file_path: str = ""


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """Apply all configured formatting rules to a copy of the DataFrame."""
    result = df.copy()
    for column, mapping in rule.enum_mappings.items():
        if column in result.columns:
            result = replace_enum_values(result, column, mapping)
    for column in rule.numeric_columns:
        if column in result.columns and pd.api.types.is_numeric_dtype(result[column]):
            result = format_numeric_column(result, column, rule.decimal_places, rule.number_format)
    for column in rule.date_columns:
        if column in result.columns:
            result = standardize_dates(result, column, rule.date_format)
    if rule.string_processing_mode != "none" and rule.string_columns:
        columns = [c for c in rule.string_columns if c in result.columns]
        if columns:
            result = process_strings(result, columns, rule.string_processing_mode)
    return result

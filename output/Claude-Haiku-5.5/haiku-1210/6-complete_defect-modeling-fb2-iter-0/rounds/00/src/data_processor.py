"""Data format operations, missing value handling and row/column transformations."""
import os
import warnings
from datetime import datetime

import pandas as pd

from data_io import CATEGORICAL, DATE, NUMERICAL, infer_data_type, normalize_path
from models import FormattingRule, TransformationOperation

MARKING_SYMBOLS = {"none": "", "single": "'", "double": '"'}
MISSING_FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill")
NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")
TRANSFORM_MODES = ("row_to_column", "column_to_row")
DELETE_SCOPES = ("any_row", "field_rows", "drop_field")


class ProcessingError(ValueError):
    """Raised when a processing operation cannot be applied."""


def _require_column(df, column):
    if column not in df.columns:
        raise ProcessingError(f"字段不存在：{column}")


def _to_text(value):
    return "" if pd.isna(value) else str(value)


def _to_number(df, column):
    """Convert a column to numbers, rejecting content that cannot be parsed."""
    _require_column(df, column)
    original = df[column]
    numeric = pd.to_numeric(original, errors="coerce")
    if numeric.notna().sum() < original.notna().sum():
        raise ProcessingError(f"字段 {column} 中包含无法识别为数值的内容。")
    return numeric


# ---------------------------------------------------------------- missing values

def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column using the given method.

    method: "mean", "median", "mode", "ffill" or "bfill".
    Returns the filled DataFrame (a copy).
    """
    _require_column(df, column)
    result = df.copy()
    series = result[column]
    key = str(method).strip().lower()
    if key in ("mean", "median"):
        if not pd.api.types.is_numeric_dtype(series):
            raise ProcessingError(f"字段 {column} 不是数值型字段，无法使用 {key} 填充。")
        fill_value = series.mean() if key == "mean" else series.median()
    elif key == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ProcessingError(f"字段 {column} 没有有效数据，无法计算众数。")
        fill_value = modes.iloc[0]
    elif key in ("ffill", "bfill"):
        result[column] = series.ffill() if key == "ffill" else series.bfill()
        return result
    else:
        raise ProcessingError(f"不支持的填充方法：{method}")
    if pd.isna(fill_value):
        raise ProcessingError(f"字段 {column} 没有可用于计算填充值的有效数据。")
    result[column] = series.fillna(fill_value)
    return result


def fill_missing_with_value(df, column, value_text):
    """Fill missing values of a column with a user-given constant."""
    _require_column(df, column)
    text = str(value_text).strip()
    if text == "":
        raise ProcessingError("填充值不能为空。")
    result = df.copy()
    if pd.api.types.is_numeric_dtype(result[column]):
        try:
            fill = float(text)
        except ValueError as exc:
            raise ProcessingError(f"字段 {column} 为数值型，填充值必须为数字。") from exc
    else:
        fill = text
    result[column] = result[column].fillna(fill)
    return result


def delete_missing_values(df, scope, column=None):
    """Delete missing values.

    scope: "any_row" (drop rows with any missing value),
           "field_rows" (drop rows where the given column is missing),
           "drop_field" (drop the given column entirely).
    """
    if scope == "any_row":
        return df.dropna().reset_index(drop=True)
    if scope == "field_rows":
        _require_column(df, column)
        return df.dropna(subset=[column]).reset_index(drop=True)
    if scope == "drop_field":
        _require_column(df, column)
        return df.drop(columns=[column])
    raise ProcessingError(f"不支持的删除方式：{scope}")


def missing_statistics(df):
    """Missing value statistics by field and by record.

    Returns a dict with keys:
      "fields": DataFrame (字段, 缺失数量, 缺失比例)
      "records": DataFrame of records containing missing values
      "overall_ratio": float
    """
    field_counts = df.isna().sum().values
    field_ratios = df.isna().mean().values if len(df) else [0.0] * df.shape[1]
    fields = pd.DataFrame({
        "字段": [str(c) for c in df.columns],
        "缺失数量": [int(v) for v in field_counts],
        "缺失比例": [float(v) for v in field_ratios],
    })

    row_missing = df.isna().sum(axis=1).values
    columns_count = max(df.shape[1], 1)
    rows = []
    for position, missing in enumerate(row_missing):
        if missing > 0:
            rows.append({
                "行序号（从1开始）": position + 1,
                "缺失数量": int(missing),
                "缺失比例": float(missing) / columns_count,
            })
    records = pd.DataFrame(rows, columns=["行序号（从1开始）", "缺失数量", "缺失比例"])
    overall = float(df.isna().values.mean()) if df.size else 0.0
    return {"fields": fields, "records": records, "overall_ratio": overall}


# ---------------------------------------------------------------- transformations

def row_to_column(df, key_column, value_column, operation):
    """Row-to-column conversion: values sharing the same key are aggregated into one text.

    Each value is wrapped as prefix + value + suffix. Adjacent items are joined by
    connector + delimiter, where connector is an optional intermediate text.
    """
    _require_column(df, key_column)
    _require_column(df, value_column)
    separator = f"{operation.connector}{operation.delimiter}"

    def build(values):
        items = [f"{operation.prefix}{_to_text(v)}{operation.suffix}"
                 for v in values if not pd.isna(v)]
        return separator.join(items)

    grouped = df.groupby(key_column, sort=False, dropna=False)[value_column].apply(build)
    result = grouped.reset_index()
    result.columns = [key_column, f"{value_column}_转换结果"]
    return result


def column_to_row(df, columns, operation):
    """Row-by-row conversion: the selected columns of each record are merged into one text.

    Each value is wrapped with the text marking (none, single or double quote),
    then prefix and suffix are added. Items are joined by connector + delimiter.
    """
    for column in columns:
        _require_column(df, column)
    marking = MARKING_SYMBOLS.get(operation.marking_mode)
    if marking is None:
        raise ProcessingError(f"不支持的文本标记方式：{operation.marking_mode}")
    separator = f"{operation.connector}{operation.delimiter}"
    texts = []
    for _, row in df[columns].iterrows():
        items = []
        for column in columns:
            value = row[column]
            if pd.isna(value):
                continue
            items.append(f"{operation.prefix}{marking}{_to_text(value)}{marking}{operation.suffix}")
        texts.append(separator.join(items))
    return pd.DataFrame({"行号": range(1, len(texts) + 1), "转换结果": texts})


# ---------------------------------------------------------------- formatting

def load_mapping_table(path_text):
    """Load an enumerated value mapping table (first two columns: original, replacement)."""
    path = normalize_path(path_text)
    if not os.path.isfile(path):
        raise ProcessingError(f"映射表文件不存在：{path}")
    extension = os.path.splitext(path)[1].lower()
    if extension == ".csv":
        try:
            table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        except UnicodeDecodeError:
            table = pd.read_csv(path, dtype=str, encoding="gbk")
    elif extension in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ProcessingError("映射表仅支持 .csv、.xlsx 或 .xls 格式。")
    if table.shape[1] < 2:
        raise ProcessingError("映射表至少需要两列：原值与替换值。")
    table = table.iloc[:, :2].dropna(how="any")
    mapping = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        mapping[str(key).strip()] = str(value).strip()
    if not mapping:
        raise ProcessingError("映射表中没有有效的映射关系。")
    return mapping


def apply_mapping(df, column, mapping):
    """Replace enumerated values of a column using the mapping dict."""
    _require_column(df, column)
    result = df.copy()

    def replace(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result[column] = result[column].map(replace)
    return result


def format_numeric(df, columns, decimal_places=None, number_format="decimal"):
    """Numerical formatting: decimal places, percentage or scientific notation."""
    if number_format not in NUMBER_FORMATS:
        raise ProcessingError(f"不支持的数值格式：{number_format}")
    places = 2 if decimal_places is None else decimal_places
    if not isinstance(places, int) or places < 0 or places > 10:
        raise ProcessingError("小数位数必须为 0 到 10 之间的整数。")
    result = df.copy()
    for column in columns:
        numeric = _to_number(df, column)
        if number_format == "decimal":
            result[column] = numeric.round(places)
        elif number_format == "percent":
            result[column] = numeric.map(lambda v: v if pd.isna(v) else f"{v * 100:.{places}f}%")
        else:
            result[column] = numeric.map(lambda v: v if pd.isna(v) else f"{v:.{places}e}")
    return result


def standardize_dates(df, columns, date_format):
    """Convert date values to a unified format. Unparseable values are kept unchanged."""
    try:
        datetime(2000, 1, 1).strftime(date_format)
    except (ValueError, TypeError) as exc:
        raise ProcessingError(f"日期格式无效：{date_format}") from exc
    result = df.copy()
    for column in columns:
        _require_column(df, column)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(df[column], errors="coerce")
        formatted = parsed.dt.strftime(date_format)
        original = df[column].astype(object)
        result[column] = formatted.where(parsed.notna(), original)
    return result


def _apply_string_mode(text, mode):
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "trim":
        return " ".join(text.split())
    if mode == "remove_spaces":
        return "".join(text.split())
    return "".join(ch for ch in text if ch.isascii() and ch.isalnum() or "\u4e00" <= ch <= "\u9fff")


def process_strings(df, columns, mode):
    """String processing: case conversion, space removal or special character filtering."""
    if mode not in STRING_MODES:
        raise ProcessingError(f"不支持的字符串处理方式：{mode}")
    result = df.copy()
    for column in columns:
        _require_column(df, column)
        result[column] = df[column].map(
            lambda v: v if pd.isna(v) else _apply_string_mode(str(v), mode))
    return result


def apply_formatting_rule(df, rule):
    """Apply a FormattingRule to the matching columns according to their inferred types."""
    result = df.copy()
    if rule is None:
        return result
    column_types = {column: infer_data_type(df[column]) for column in df.columns}
    if rule.date_format:
        date_columns = [c for c in df.columns if column_types[c] == DATE]
        if date_columns:
            result = standardize_dates(result, date_columns, rule.date_format)
    if rule.string_processing_mode:
        text_columns = [c for c in df.columns if column_types[c] == CATEGORICAL]
        if text_columns:
            result = process_strings(result, text_columns, rule.string_processing_mode)
    if rule.decimal_places is not None or rule.number_format:
        numeric_columns = [c for c in df.columns if column_types[c] == NUMERICAL]
        if numeric_columns:
            result = format_numeric(result, numeric_columns,
                                    rule.decimal_places, rule.number_format or "decimal")
    return result

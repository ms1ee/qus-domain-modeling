"""Data format operations, missing value handling and formatting rules."""
import datetime as _dt
import os
import re
import warnings

import pandas as pd

from data_io import infer_data_type, is_numeric_series
from models import FormattingRule

FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill")
STRING_MODES = {
    "upper": "转换为大写",
    "lower": "转换为小写",
    "title": "首字母大写",
    "trim": "去除首尾空格",
    "remove_spaces": "去除所有空白字符",
    "remove_special": "过滤特殊字符（保留字母、数字、下划线、中文和空格）",
}
TEXT_MARKING_MODES = {"none": ("", ""), "single": ("'", "'"), "double": ('"', '"')}
DEFAULT_DATE_FORMAT = "%Y-%m-%d"


def check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段“{column}”不存在。")


def check_numeric(df, column):
    check_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段“{column}”不是数值型字段。")


def validate_date_format(date_format):
    if not date_format or not str(date_format).strip():
        raise ValueError("日期格式不能为空。")
    try:
        _dt.datetime(2024, 1, 2, 3, 4, 5).strftime(date_format)
    except ValueError as exc:
        raise ValueError(f"日期格式无效：{exc}") from exc
    return date_format


# ---------------------------------------------------------------- missing values

def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column using mean/median/mode/ffill/bfill."""
    check_column(df, column)
    if not isinstance(method, str) or method.lower() not in FILL_METHODS:
        raise ValueError("不支持的填充方法，可选：mean、median、mode、ffill、bfill。")
    method = method.lower()
    result = df.copy()
    series = df[column]
    if method in ("mean", "median"):
        if not is_numeric_series(series):
            raise ValueError("均值或中位数填充仅适用于数值型字段。")
        value = series.mean() if method == "mean" else series.median()
        if pd.isna(value):
            raise ValueError("该字段没有可用于计算的非缺失值。")
        result[column] = series.fillna(value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用于计算众数的非缺失值。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    else:
        result[column] = series.bfill()
    return result


def fill_missing_constant(df, column, value):
    """Fill missing values of a column with a constant value."""
    check_column(df, column)
    result = df.copy()
    fill_value = value
    if is_numeric_series(df[column]):
        try:
            fill_value = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("数值字段的填充常量必须为数字。") from exc
    result[column] = df[column].fillna(fill_value)
    return result


def missing_statistics(df):
    """Return (field_stats DataFrame, record_stats dict)."""
    total = len(df)
    missing = df.isna()
    field_stats = pd.DataFrame({
        "缺失数量": missing.sum(),
        "缺失比例": missing.mean() if total else 0.0,
    })
    per_row = missing.sum(axis=1)
    record_stats = {
        "记录总数": int(total),
        "含缺失值的记录数": int((per_row > 0).sum()),
        "完整记录数": int((per_row == 0).sum()),
        "记录缺失比例": float((per_row > 0).mean()) if total else 0.0,
    }
    return field_stats, record_stats


def drop_missing_records(df, columns=None):
    """Delete records containing missing values (in the given columns or all)."""
    if columns:
        for column in columns:
            check_column(df, column)
        return df.dropna(subset=list(columns)).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


def drop_missing_fields(df, threshold=1.0):
    """Delete fields whose missing ratio is greater than or equal to threshold."""
    if not 0 < threshold <= 1:
        raise ValueError("缺失率阈值必须大于 0 且不大于 1。")
    ratios = df.isna().mean()
    to_drop = ratios[ratios >= threshold].index.tolist()
    return df.drop(columns=to_drop)


# ---------------------------------------------------------------- row/column transform

def row_to_column(df, key_column, value_column, delimiter=",", prefix="", suffix=""):
    """Aggregate values of value_column by key_column into one delimited cell per key."""
    check_column(df, key_column)
    check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    work = df[[key_column, value_column]].dropna()
    groups = {}
    for key, value in zip(work[key_column], work[value_column]):
        groups.setdefault(key, []).append(f"{prefix}{value}{suffix}")
    rows = [{key_column: k, value_column: delimiter.join(v)} for k, v in groups.items()]
    return pd.DataFrame(rows, columns=[key_column, value_column])


def column_to_row(df, columns, delimiter=",", connector="", prefix="", suffix="", text_marking="none"):
    """Convert each row of the selected columns into one text line (row-by-row mode)."""
    if not columns:
        raise ValueError("请至少选择一个字段。")
    for column in columns:
        check_column(df, column)
    if text_marking not in TEXT_MARKING_MODES:
        raise ValueError("文本标记方式无效，可选：none、single、double。")
    left, right = TEXT_MARKING_MODES[text_marking]
    outputs = []
    for _, row in df[columns].iterrows():
        pieces = []
        for column in columns:
            value = row[column]
            text = "" if pd.isna(value) else str(value)
            piece = f"{left}{text}{right}"
            if connector:
                piece = f"{column}{connector}{piece}"
            pieces.append(f"{prefix}{piece}{suffix}")
        outputs.append(delimiter.join(pieces))
    return pd.DataFrame({"行号": range(1, len(df) + 1), "转换结果": outputs})


# ---------------------------------------------------------------- formatting

def _read_csv_table(path):
    last_error = None
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, header=None, encoding=encoding, dtype=str)
        except UnicodeDecodeError as exc:
            last_error = exc
    raise ValueError(f"无法识别映射表文件编码：{last_error}")


def load_mapping_table(path):
    """Load a key-value mapping table (first two columns) into a dict."""
    if not path or not os.path.isfile(path):
        raise ValueError("映射表文件不存在，请检查路径。")
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            table = _read_csv_table(path)
        elif ext in (".xlsx", ".xls"):
            table = pd.read_excel(path, header=None)
        else:
            raise ValueError("映射表仅支持 .xlsx、.xls 或 .csv 格式。")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"读取映射表失败：{exc}") from exc
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、替换值）。")
    mapping = {}
    for index, (raw_key, raw_value) in enumerate(table.iloc[:, :2].itertuples(index=False)):
        if pd.isna(raw_key):
            continue
        key = str(raw_key).strip()
        if not key:
            continue
        if index == 0 and key.lower() in ("key", "键", "原值"):
            continue
        mapping[key] = "" if pd.isna(raw_value) else str(raw_value).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的键值对。")
    return mapping


def replace_enum_values(df, column, mapping):
    """Replace enumerated values of a field according to the mapping dict."""
    check_column(df, column)
    result = df.copy()
    result[column] = df[column].map(
        lambda v: v if pd.isna(v) else mapping.get(str(v).strip(), v)
    )
    return result


def format_numeric(df, column, decimal_places=2, percentage=False, scientific=False):
    """Format a numeric field: rounding, percentage (string) or scientific notation (string)."""
    check_numeric(df, column)
    if isinstance(decimal_places, bool) or not isinstance(decimal_places, int) \
            or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数应为 0 至 10 之间的整数。")
    if percentage and scientific:
        raise ValueError("百分比格式与科学计数法不能同时使用。")
    result = df.copy()
    series = df[column]

    def _fmt(value):
        if pd.isna(value):
            return value
        if percentage:
            return f"{value * 100:.{decimal_places}f}%"
        return f"{value:.{decimal_places}e}"

    if percentage or scientific:
        result[column] = series.map(_fmt)
    else:
        result[column] = series.round(decimal_places)
    return result


def standardize_dates(df, column, date_format=DEFAULT_DATE_FORMAT):
    """Convert date values of a field into a unified format string."""
    check_column(df, column)
    fmt = validate_date_format(date_format)
    series = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), series)
    return result


def process_strings(df, column, mode):
    """Process string values: case conversion, space removal, special character filtering."""
    check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式无效。")
    funcs = {
        "upper": lambda s: s.upper(),
        "lower": lambda s: s.lower(),
        "title": lambda s: s.title(),
        "trim": lambda s: s.strip(),
        "remove_spaces": lambda s: re.sub(r"\s+", "", s),
        "remove_special": lambda s: re.sub(r"[^\w\s]", "", s),
    }
    func = funcs[mode]
    result = df.copy()
    result[column] = df[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


def apply_formatting_rule(df, rule: FormattingRule):
    """Apply a FormattingRule to all applicable columns and return a new DataFrame."""
    result = df.copy()
    for column in list(result.columns):
        series = result[column]
        if is_numeric_series(series):
            if rule.percentageFormat or rule.scientificNotation:
                places = rule.decimalPlaces if rule.decimalPlaces is not None else 2
                result = format_numeric(
                    result, column, places,
                    percentage=rule.percentageFormat,
                    scientific=rule.scientificNotation and not rule.percentageFormat,
                )
            elif rule.decimalPlaces is not None:
                result[column] = series.round(rule.decimalPlaces)
            continue
        if rule.dateFormat and infer_data_type(series) == "date":
            result = standardize_dates(result, column, rule.dateFormat)
        if rule.stringProcessingMode:
            result = process_strings(result, column, rule.stringProcessingMode)
    return result

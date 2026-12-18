"""Data format operations and data cleaning.

Covers row/column transformation, enumerated value replacement, numeric/date/string
formatting, missing value handling and outlier handling.
"""

import re
import warnings

import pandas as pd
from pandas.api import types as ptypes

import analysis

TEXT_QUOTES = {"none": "", "single": "'", "double": '"'}
QUOTE_LABELS = {"none": "不加标记", "single": "单引号 ' '", "double": "双引号 \" \""}
DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
DATE_LABELS = {"date": "YYYY-MM-DD", "datetime": "YYYY-MM-DDTHH:MM:SS"}
NUMBER_MODE_LABELS = {"fixed": "固定小数位", "percent": "百分比", "scientific": "科学计数法"}
STRING_MODE_LABELS = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "trim": "去除首尾空格",
    "remove_spaces": "去除全部空格",
    "filter_special": "过滤特殊字符",
}
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_ACTIONS = ("mark", "replace")
MISSING_FILL_METHODS = ("mean", "median", "mode")
CUSTOM_PREFIX = "custom:"


def _require_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _require_numeric(df, column):
    _require_column(df, column)
    if not analysis.is_plain_numeric(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段。")


# ---------------------------------------------------------------------------
# Row / column transformation
# ---------------------------------------------------------------------------

def row_to_column(df, key_column, value_column, mode="wide", delimiter=",",
                  connector="", prefix="", suffix=""):
    """Row-to-column conversion grouped by the aggregation key.

    mode "wide": the values of each key are expanded into columns
    (value_1, value_2, ...), one output row per key.
    mode "merge": the values of each key are merged into one cell, separated by
    delimiter (with the optional connector placed before each delimiter).
    prefix and suffix are applied to every value.
    """
    _require_column(df, key_column)
    _require_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    if mode not in ("wide", "merge"):
        raise ValueError("输出方式仅支持 wide 或 merge。")

    work = df.dropna(subset=[key_column])
    items = {}
    for key, value in zip(work[key_column], work[value_column]):
        bucket = items.setdefault(key, [])
        if pd.isna(value):
            continue
        bucket.append(f"{prefix}{value}{suffix}")

    if mode == "merge":
        separator = f"{connector}{delimiter}"
        merged_column = f"{value_column}合并结果"
        rows = [{key_column: key, merged_column: separator.join(values)}
                for key, values in items.items()]
        return pd.DataFrame(rows, columns=[key_column, merged_column])

    width = max((len(values) for values in items.values()), default=0)
    columns = [key_column] + [f"{value_column}_{i}" for i in range(1, width + 1)]
    rows = []
    for key, values in items.items():
        row = {key_column: key}
        for i in range(width):
            row[f"{value_column}_{i + 1}"] = values[i] if i < len(values) else None
        rows.append(row)
    return pd.DataFrame(rows, columns=columns)


def column_to_row(df, columns, quote="none", connector="", prefix="", suffix=""):
    """Column-to-row conversion: each row's selected fields are joined by a comma.

    quote selects the text marking mode: "none", "single" (') or "double" (").
    Quote characters inside values are escaped by doubling them.
    """
    if quote not in TEXT_QUOTES:
        raise ValueError("文本标记方式仅支持 none、single 或 double。")
    if not columns:
        raise ValueError("请至少选择一个字段。")
    for column in columns:
        _require_column(df, column)
    quote_char = TEXT_QUOTES[quote]

    def wrap(value):
        text = "" if pd.isna(value) else str(value)
        if quote_char:
            text = quote_char + text.replace(quote_char, quote_char * 2) + quote_char
        return f"{prefix}{text}{suffix}"

    separator = f"{connector},"
    results = []
    for values in df[list(columns)].itertuples(index=False, name=None):
        results.append(separator.join(wrap(v) for v in values))
    return pd.DataFrame({"逐行合并结果": results})


# ---------------------------------------------------------------------------
# Data formatting
# ---------------------------------------------------------------------------

def parse_mapping_text(text):
    """Parse 'old=new' pairs separated by comma or semicolon into a dict."""
    mapping = {}
    for part in re.split(r"[,;，；]", text):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射项格式错误：{part}，应为 原值=新值。")
        old, new = part.split("=", 1)
        old = old.strip()
        if not old:
            raise ValueError("映射的原值不能为空。")
        mapping[old] = new.strip()
    if not mapping:
        raise ValueError("映射规则不能为空。")
    return mapping


def replace_enum(df, column, mapping):
    """Replace enumerated values using a mapping dict (values not in mapping are kept)."""
    _require_column(df, column)
    result = df.copy()

    def convert(value):
        if pd.isna(value):
            return value
        candidates = [str(value)]
        if isinstance(value, float) and value.is_integer():
            candidates.append(str(int(value)))
        for key in candidates:
            if key in mapping:
                return mapping[key]
        return value

    result[column] = result[column].map(convert)
    return result


def format_numeric(df, columns, mode="fixed", decimals=2):
    """Numeric formatting: fixed decimals, percentage or scientific notation."""
    if mode not in NUMBER_MODE_LABELS:
        raise ValueError("数值格式类型仅支持 fixed、percent 或 scientific。")
    if decimals < 0:
        raise ValueError("小数位数不能为负数。")
    result = df.copy()
    for column in columns:
        _require_numeric(result, column)
        series = result[column]
        if mode == "fixed":
            result[column] = series.round(decimals)
        elif mode == "percent":
            result[column] = series.map(
                lambda v: v if pd.isna(v) else f"{v * 100:.{decimals}f}%")
        else:
            result[column] = series.map(
                lambda v: v if pd.isna(v) else f"{v:.{decimals}e}")
    return result


def standardize_dates(df, column, fmt="date"):
    """Convert date values to ISO 8601 text. Unparseable values are kept unchanged."""
    _require_column(df, column)
    if fmt not in DATE_FORMATS:
        raise ValueError("日期格式仅支持 date 或 datetime。")
    series = df[column]
    if analysis.is_plain_numeric(series):
        raise ValueError(f"字段 {column} 为数值型，无法进行日期标准化。")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(series, errors="coerce", format="mixed")
        except (TypeError, ValueError):
            parsed = pd.to_datetime(series, errors="coerce")
    formatted = parsed.dt.strftime(DATE_FORMATS[fmt])
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), series)
    return result


def process_string(df, column, mode):
    """String processing: case conversion, space removal and special character filtering."""
    _require_column(df, column)
    transforms = {
        "upper": lambda s: s.upper(),
        "lower": lambda s: s.lower(),
        "title": lambda s: s.title(),
        "trim": lambda s: s.strip(),
        "remove_spaces": lambda s: re.sub(r"\s+", "", s),
        "filter_special": lambda s: re.sub(r"[^\w]", "", s),
    }
    if mode not in transforms:
        raise ValueError("字符串处理方式不受支持。")
    func = transforms[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: func(v) if isinstance(v, str) else v)
    return result


def describe_rule(rule):
    """Human readable description of a formatting rule."""
    kind = rule["type"]
    if kind == "enum":
        pairs = ", ".join(f"{k}→{v}" for k, v in rule["mapping"].items())
        return f"枚举值替换 [{rule['column']}]：{pairs}"
    if kind == "number":
        columns = ", ".join(str(c) for c in rule["columns"])
        return (f"数值格式化 [{columns}]：{NUMBER_MODE_LABELS[rule['mode']]}，"
                f"小数位 {rule['decimals']}")
    if kind == "date":
        return f"日期标准化 [{rule['column']}]：{DATE_LABELS[rule['fmt']]}"
    if kind == "string":
        return f"字符串处理 [{rule['column']}]：{STRING_MODE_LABELS[rule['mode']]}"
    return f"未知规则：{kind}"


def apply_rules(df, rules):
    """Apply a list of registered formatting rules (dicts) to df in order."""
    result = df.copy()
    for rule in rules:
        kind = rule["type"]
        if kind == "enum":
            result = replace_enum(result, rule["column"], rule["mapping"])
        elif kind == "number":
            result = format_numeric(result, rule["columns"], mode=rule["mode"],
                                    decimals=rule["decimals"])
        elif kind == "date":
            result = standardize_dates(result, rule["column"], fmt=rule["fmt"])
        elif kind == "string":
            result = process_string(result, rule["column"], mode=rule["mode"])
        else:
            raise ValueError(f"未知的格式规则类型：{kind}")
    return result


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

def missing_statistics(df):
    """Record-level missing value statistics (no per-field statistics)."""
    total = len(df)
    rows_with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "总记录数": total,
        "含缺失值记录数": rows_with_missing,
        "完整记录数": total - rows_with_missing,
        "含缺失值记录占比": (rows_with_missing / total) if total else 0.0,
    }


def drop_missing_rows(df, columns=None, how="any"):
    """Delete records with missing values in the given columns (all columns if None)."""
    if how not in ("any", "all"):
        raise ValueError("删除规则仅支持 any 或 all。")
    if columns:
        for column in columns:
            _require_column(df, column)
    return df.dropna(subset=list(columns) if columns else None, how=how).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a numerical field.

    method: "mean", "median", "mode", or "custom:<number>" for a custom value.
    Returns a new DataFrame; the input is not modified.
    """
    _require_numeric(df, column)
    method_text = str(method).strip()
    lowered = method_text.lower()
    series = df[column]
    if lowered == "mean":
        value = series.mean()
    elif lowered == "median":
        value = series.median()
    elif lowered == "mode":
        modes = series.mode()
        if modes.empty:
            raise ValueError("该字段没有有效数据，无法计算众数。")
        value = modes.iloc[0]
    elif lowered.startswith(CUSTOM_PREFIX):
        raw_value = method_text[len(CUSTOM_PREFIX):].strip()
        try:
            value = float(raw_value)
        except ValueError as exc:
            raise ValueError("自定义填充值必须为数值。") from exc
    else:
        raise ValueError("填充方式仅支持 mean（均值）、median（中位数）、mode（众数）或自定义值。")
    if pd.isna(value):
        raise ValueError("该字段没有有效数据，无法计算填充值。")
    result = df.copy()
    result[column] = series.fillna(value)
    return result


# ---------------------------------------------------------------------------
# Outliers
# ---------------------------------------------------------------------------

def handle_outliers(df, column, method="iqr", action="mark", zscore_threshold=3.0):
    """Outlier handling for a numerical field.

    method "iqr": bounds from 1.5 * IQR. method "zscore": bounds mean +/- threshold * std,
    and a column "<column>_Z分数" with the Z-score normalised values is added.
    action "mark": adds a boolean column "<column>_异常标记" only.
    action "replace": additionally clips outliers to the boundary values.
    """
    _require_numeric(df, column)
    if method not in OUTLIER_METHODS:
        raise ValueError("异常值检测方法仅支持 iqr 或 zscore。")
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式仅支持 mark 或 replace。")
    result = df.copy()
    values = result[column].astype(float)
    if method == "iqr":
        _, _, lower, upper = analysis.compute_iqr_bounds(values)
    else:
        if zscore_threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0。")
        result[f"{column}_Z分数"] = analysis.zscore_series(values)
        lower, upper = analysis.zscore_bounds(values, zscore_threshold)
    mask = (values < lower) | (values > upper)
    result[f"{column}_异常标记"] = mask.fillna(False).astype(bool)
    if action == "replace":
        result[column] = values.clip(lower=lower, upper=upper)
    return result

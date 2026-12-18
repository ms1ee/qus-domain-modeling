"""Data format operations, formatting rules and data cleaning transformations."""
import re

import pandas as pd

import analysis

COMMA = ","
MARKING_QUOTES = {"none": "", "single": "'", "double": '"'}
NUMBER_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "trim", "remove_spaces", "filter_special")

MEAN_ALIASES = {"mean", "average", "avg", "均值", "平均值", "平均数"}
MEDIAN_ALIASES = {"median", "中位数"}
MODE_ALIASES = {"mode", "most_frequent", "most_common", "众数", "眾數"}


def _require_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def _require_numeric(df, column):
    _require_column(df, column)
    if not analysis.is_numeric_column(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值字段")


def _text(value):
    return "" if pd.isna(value) else analysis.label_of(value)


def _normalize_method(method):
    text = str(method).strip().lower()
    return re.sub(r"[\s\-]+", "_", text)


# ------------------------------------------------------------ missing values
def handle_missing_values_fill(df, column, method):
    """Fill missing values of a field.

    method: 'mean', 'median', 'mode' (aliases accepted), or a custom numeric
    value given as string. Mode filling works for any field type; mean, median
    and custom values apply to numerical fields only.
    Returns the filled DataFrame (input is not modified).
    """
    _require_column(df, column)
    result = df.copy()
    series = result[column]
    key = _normalize_method(method)
    raw_key = str(method).strip().lower()

    if key in MODE_ALIASES or raw_key in MODE_ALIASES:
        modes = series.mode()
        if modes.empty:
            raise ValueError("无法计算众数，该字段没有有效数据")
        value = modes.iloc[0]
        result[column] = series.fillna(value)
        return result

    _require_numeric(df, column)
    if key in MEAN_ALIASES or raw_key in MEAN_ALIASES:
        value = series.mean()
    elif key in MEDIAN_ALIASES or raw_key in MEDIAN_ALIASES:
        value = series.median()
    else:
        try:
            value = float(method)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"无效的填充方式或自定义值: {method}") from exc

    if pd.isna(value):
        raise ValueError("该字段没有有效数据，无法计算填充值")
    result[column] = series.fillna(value)
    return result


def drop_missing_rows(df, columns=None):
    """Delete records with missing values (in all fields or in given fields)."""
    return df.dropna(subset=columns if columns else None).reset_index(drop=True)


# ----------------------------------------------------------------- outliers
def handle_outliers(df, column, method="iqr", mode="mark", threshold=3.0):
    """Mark or replace outliers.

    method: 'iqr' or 'zscore'; mode: 'mark' (adds boolean column) or 'replace'
    (outliers are replaced by the boundary values).
    """
    _require_numeric(df, column)
    if method == "iqr":
        mask = analysis.iqr_outlier_mask(df, column)
        lower, upper = analysis.iqr_bounds(df[column])
    elif method == "zscore":
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于0")
        mask = analysis.zscore_outlier_mask(df, column, threshold)
        lower, upper = analysis.zscore_bounds(df[column], threshold)
    else:
        raise ValueError("异常值检测方法只能是 iqr 或 zscore")

    result = df.copy()
    if mode == "mark":
        result[f"{column}_异常标记"] = mask.values
    elif mode == "replace":
        series = result[column]
        result[column] = series.where(~mask, series.clip(lower, upper))
    else:
        raise ValueError("处理方式只能是 mark 或 replace")
    return result


def zscore_normalize(df, column):
    """Add a column with the Z-score normalised values of a numerical field."""
    _require_numeric(df, column)
    result = df.copy()
    result[f"{column}_zscore"] = analysis.zscore_series(df[column])
    return result


# --------------------------------------------------------- format operations
def parse_mapping(text):
    """Parse 'key=value' pairs separated by ';' or ',' into a dict."""
    mapping = {}
    for part in re.split(r"[;,，；]", text):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射项 '{part}' 格式错误，应为 原值=新值")
        key, value = (item.strip() for item in part.split("=", 1))
        if not key:
            raise ValueError("原值不能为空")
        if key in mapping:
            raise ValueError(f"原值 '{key}' 重复定义")
        mapping[key] = value
    if not mapping:
        raise ValueError("映射关系不能为空")
    return mapping


def enum_replace(df, column, mapping):
    """Replace enumerated values according to a mapping dict."""
    _require_column(df, column)
    result = df.copy()
    result[column] = result[column].map(
        lambda v: mapping.get(analysis.label_of(v), v) if pd.notna(v) else v
    )
    return result


def format_numeric(df, column, mode="decimal", decimal_places=2):
    """Numeric formatting: decimal places, percentage or scientific notation."""
    _require_numeric(df, column)
    if mode not in NUMBER_MODES:
        raise ValueError("数值格式只能是 decimal、percent 或 scientific")
    if not 0 <= int(decimal_places) <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间")
    dp_places = int(decimal_places)
    result = df.copy()
    series = result[column]
    if mode == "decimal":
        result[column] = series.round(dp_places)
    elif mode == "percent":
        result[column] = series.map(
            lambda v: f"{v * 100:.{dp_places}f}%" if pd.notna(v) else v
        )
    else:
        result[column] = series.map(
            lambda v: f"{v:.{dp_places}e}" if pd.notna(v) else v
        )
    return result


def _to_iso(value):
    if pd.isna(value):
        return value
    try:
        ts = pd.Timestamp(value)
    except (ValueError, TypeError):
        return value
    if pd.isna(ts):
        return value
    if ts.hour == 0 and ts.minute == 0 and ts.second == 0 and ts.microsecond == 0:
        return ts.strftime("%Y-%m-%d")
    return ts.strftime("%Y-%m-%dT%H:%M:%S")


def standardize_dates(df, column):
    """Convert date values to ISO 8601 text. Unparseable values are kept."""
    _require_column(df, column)
    if analysis.is_numeric_column(df[column]):
        raise ValueError("数值字段不能进行日期标准化")
    result = df.copy()
    result[column] = result[column].map(_to_iso)
    return result


def process_strings(df, column, mode):
    """String processing: upper/lower case, trim, remove spaces, filter special characters."""
    _require_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式不合法")

    def convert(value):
        if pd.isna(value):
            return value
        text = analysis.label_of(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "trim":
            return text.strip()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^\w\s]", "", text)

    result = df.copy()
    result[column] = result[column].map(convert)
    return result


def row_to_column(df, key_column, value_column, delimiter=",", connector="",
                  prefix="", suffix=""):
    """Row-to-column conversion: values sharing the same key are aggregated
    into one row, joined with the delimiter (followed by the connector)."""
    _require_column(df, key_column)
    _require_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同")
    if not delimiter:
        raise ValueError("分隔符不能为空")
    sep = delimiter + connector

    def join_values(values):
        return sep.join(f"{prefix}{_text(v)}{suffix}" for v in values)

    grouped = (
        df.groupby(key_column, sort=False, dropna=False)[value_column]
        .apply(list)
        .reset_index()
    )
    grouped[value_column] = grouped[value_column].map(join_values)
    return grouped


def column_to_row(df, columns, connector="", prefix="", suffix="", marking="none"):
    """Column-to-row (row-by-row) conversion: for each record the selected
    fields are concatenated with a comma (always), followed by the connector.
    marking: 'none', 'single' (') or 'double' (") text marking."""
    if marking not in MARKING_QUOTES:
        raise ValueError("文本标记方式只能是 none、single 或 double")
    if not columns:
        raise ValueError("请至少选择一个字段")
    for col in columns:
        _require_column(df, col)
    quote = MARKING_QUOTES[marking]
    sep = COMMA + connector

    def wrap(value):
        text = f"{prefix}{_text(value)}{suffix}"
        if quote:
            text = quote + text.replace(quote, quote * 2) + quote
        return text

    records = df[list(columns)].to_dict("records")
    rows = [sep.join(wrap(record[col]) for col in columns) for record in records]
    return pd.DataFrame({"行结果": rows})


def apply_formatting_rules(df, rules):
    """Apply configured formatting rules to the DataFrame (returns a new DataFrame)."""
    result = df.copy()
    for rule in rules:
        if rule.column not in result.columns:
            continue
        try:
            if rule.ruleType == "enum":
                result = enum_replace(result, rule.column, rule.mapping)
            elif rule.ruleType == "number":
                result = format_numeric(result, rule.column, rule.numberFormat,
                                        rule.decimalPlaces)
            elif rule.ruleType == "date":
                result = standardize_dates(result, rule.column)
            elif rule.ruleType == "string":
                result = process_strings(result, rule.column, rule.stringProcessingMode)
        except (KeyError, ValueError):
            continue
    return result

"""Data format operations, formatting rules and cleaning transformations."""
import re
import warnings

import pandas as pd

try:
    from . import analysis
except ImportError:  # loaded as a top-level module (src/ on sys.path)
    import analysis

QUOTE_MODES = ("none", "single", "double")
DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
STRING_MODES = ("upper", "lower", "title", "strip_spaces", "filter_special")
NUMERIC_FORMAT_MODES = ("fixed", "percent", "scientific")
OUTLIER_ACTIONS = ("mark", "replace")
MISSING_HOW = ("any", "all")
SPECIAL_CHARS = re.compile(r"[^\w\s]", re.UNICODE)
WHITESPACE = re.compile(r"\s+")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def apply_quote(text, quote):
    """Wrap text with single/double quotes according to the quote mode."""
    if quote not in QUOTE_MODES:
        raise ValueError("文本标记方式无效。")
    if quote == "single":
        return f"'{text}'"
    if quote == "double":
        return f'"{text}"'
    return text


# ---------------------------------------------------------------- row/column

def row_to_column(df, key_column, value_column, connector=",", prefix="", suffix=""):
    """Aggregate value_column per key_column, joining values with connector."""
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    work = df[[key_column, value_column]].dropna(subset=[key_column, value_column])

    def join_values(values):
        return connector.join(f"{prefix}{v}{suffix}" for v in values)

    grouped = work.groupby(key_column, sort=False)[value_column].apply(join_values)
    return grouped.reset_index()


def column_to_row(df, column, prefix="", suffix="", quote="none"):
    """Split each cell of `column` by comma into separate rows (row-by-row mode)."""
    _check_column(df, column)
    if quote not in QUOTE_MODES:
        raise ValueError("文本标记方式无效。")

    def split_cell(value):
        if pd.isna(value):
            return []
        return [p.strip() for p in str(value).split(",") if p.strip() != ""]

    out = df.copy()
    out[column] = out[column].map(split_cell)
    out = out.explode(column)
    out = out.dropna(subset=[column])
    out[column] = out[column].map(lambda t: apply_quote(f"{prefix}{t}{suffix}", quote))
    return out.reset_index(drop=True)


# --------------------------------------------------------------- formatting

def replace_enum(df, column, mapping):
    """Replace enumerated values using a {original: new} mapping."""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射规则不能为空。")
    str_map = {str(k): v for k, v in mapping.items()}
    out = df.copy()
    out[column] = out[column].map(lambda v: v if pd.isna(v) else str_map.get(str(v), v))
    return out


def format_numeric(df, column, decimals=2, mode="fixed"):
    """Format numeric field: fixed decimals, percentage, or scientific notation."""
    analysis.check_numeric(df, column)
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError("数值格式类型无效。")
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为非负整数。")
    out = df.copy()
    series = pd.to_numeric(out[column], errors="coerce")
    if mode == "fixed":
        out[column] = series.round(decimals)
    elif mode == "percent":
        out[column] = series.map(lambda v: v if pd.isna(v) else f"{v * 100:.{decimals}f}%")
    else:
        out[column] = series.map(lambda v: v if pd.isna(v) else f"{v:.{decimals}e}")
    return out


def standardize_dates(df, column, fmt="date"):
    """Convert a date field to ISO 8601 text."""
    _check_column(df, column)
    if fmt not in DATE_FORMATS:
        raise ValueError("日期格式无效，请选择 date 或 datetime。")
    out = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(out[column], errors="coerce")
    failed = out[column].notna() & parsed.isna()
    if failed.any():
        raise ValueError(f"字段 '{column}' 中有 {int(failed.sum())} 个值无法识别为日期。")
    out[column] = parsed.dt.strftime(DATE_FORMATS[fmt])
    return out


def string_process(df, column, mode):
    """Case conversion, space removal and special character filtering."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效。")
    funcs = {
        "upper": lambda t: t.upper(),
        "lower": lambda t: t.lower(),
        "title": lambda t: t.title(),
        "strip_spaces": lambda t: WHITESPACE.sub("", t),
        "filter_special": lambda t: SPECIAL_CHARS.sub("", t),
    }
    func = funcs[mode]
    out = df.copy()
    out[column] = out[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return out


# ------------------------------------------------------------- cleaning

def missing_summary(df):
    """Record-level missing value statistics."""
    total = len(df)
    with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "total_records": total,
        "records_with_missing": with_missing,
        "complete_records": total - with_missing,
        "missing_ratio": (with_missing / total) if total else 0.0,
    }


def delete_missing(df, how="any", subset=None):
    """Delete records containing missing values."""
    if how not in MISSING_HOW:
        raise ValueError("删除规则无效。")
    return df.dropna(how=how, subset=subset).reset_index(drop=True)


def _first_mode(series):
    """Most frequent non-missing value; ties resolved by first appearance in the data."""
    non_null = series.dropna()
    if non_null.empty:
        raise ValueError("该字段没有可用的众数。")
    counts = non_null.value_counts()
    top = set(counts[counts == counts.max()].index)
    for value in non_null:
        if value in top:
            return value
    raise ValueError("该字段没有可用的众数。")


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a numerical column.

    method: 'mean', 'median', 'mode', or 'custom:<number>'.
    """
    analysis.check_numeric(df, column)
    out = df.copy()
    series = pd.to_numeric(out[column], errors="coerce")
    method_text = str(method).strip()
    if method_text.lower().startswith("custom:"):
        raw = method_text[len("custom:"):].strip()
        try:
            value = float(raw)
        except ValueError:
            raise ValueError("自定义填充值必须为数字。")
    else:
        name = method_text.lower()
        if name == "mean":
            value = series.mean()
        elif name == "median":
            value = series.median()
        elif name == "mode":
            value = _first_mode(series)
        else:
            raise ValueError("不支持的填充方式，请使用 mean、median、mode 或 custom:数值。")
    if pd.isna(value):
        raise ValueError("该字段没有有效数据，无法计算填充值。")
    out[column] = series.fillna(value)
    return out


def handle_outliers(df, column, action="mark"):
    """Mark IQR outliers in a new flag column, or replace them with boundary values."""
    analysis.check_numeric(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式无效。")
    lower, upper = analysis.iqr_bounds(df[column])
    values = pd.to_numeric(df[column], errors="coerce")
    out = df.copy()
    if action == "mark":
        mask = (values < lower) | (values > upper)
        out[f"{column}_is_outlier"] = mask
    else:
        out[column] = values.clip(lower, upper)
    return out

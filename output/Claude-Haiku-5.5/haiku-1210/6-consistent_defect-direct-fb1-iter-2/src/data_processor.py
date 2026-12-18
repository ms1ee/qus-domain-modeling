"""Data format operations (row/column transform, formatting) and cleaning utilities."""

import re
import warnings

import pandas as pd

try:
    from .analysis import check_column, iqr_bounds, most_frequent
except ImportError:
    from analysis import check_column, iqr_bounds, most_frequent

QUOTE_MODES = {"none": "", "single": "'", "double": '"'}
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")
NUMBER_MODES = ("fixed", "percent", "scientific")
DATE_MODES = ("date", "datetime")
OUTLIER_ACTIONS = ("mark", "replace", "remove")
RULE_ENUM = "enum"
RULE_NUMBER = "number"
RULE_DATE = "date"
RULE_STRING = "string"

_FILL_ALIASES = {
    "mean": "mean", "average": "mean", "avg": "mean", "均值": "mean", "平均值": "mean",
    "median": "median", "中位数": "median",
    "mode": "mode", "众数": "mode",
}


def _join(items, delimiter, connector):
    """Join items by delimiter; the connector text follows each delimiter."""
    separator = f"{delimiter}{connector}"
    return separator.join(items)


# ---------------------------------------------------------------------------
# Row / column transformation
# ---------------------------------------------------------------------------

def aggregate_rows_to_columns(df, key_column, value_column, delimiter=",",
                              connector="", prefix="", suffix=""):
    """Row-to-column conversion: group by key and merge values into one cell per key."""
    check_column(df, key_column)
    check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键与值字段不能相同")
    if not delimiter:
        raise ValueError("分隔符不能为空")
    work = df[[key_column, value_column]].dropna(subset=[key_column])
    result_column = f"{value_column}_合并"
    rows = []
    for key, values in work.groupby(key_column, sort=False)[value_column]:
        items = [f"{prefix}{v}{suffix}" for v in values.dropna()]
        rows.append({key_column: key, result_column: _join(items, delimiter, connector)})
    return pd.DataFrame(rows, columns=[key_column, result_column])


def columns_to_rows(df, columns, quote_mode="none", connector="", prefix="",
                    suffix="", output_column="合并文本"):
    """Column-to-row conversion (row-by-row): merge selected fields of each row with comma."""
    if not columns:
        raise ValueError("请至少选择一个字段")
    for column in columns:
        check_column(df, column)
    if quote_mode not in QUOTE_MODES:
        raise ValueError("文本标记方式无效")
    quote = QUOTE_MODES[quote_mode]
    texts = []
    for row in df[columns].itertuples(index=False, name=None):
        items = []
        for value in row:
            if pd.isna(value):
                continue
            body = f"{prefix}{value}{suffix}"
            if quote:
                body = quote + body.replace(quote, quote * 2) + quote
            items.append(body)
        texts.append(_join(items, ",", connector))
    return pd.DataFrame({output_column: texts})


# ---------------------------------------------------------------------------
# Formatting operations
# ---------------------------------------------------------------------------

def replace_enum_values(df, column, mapping):
    """Replace enumerated values using a mapping dict (original -> new)."""
    check_column(df, column)
    if not mapping:
        raise ValueError("映射关系不能为空")
    str_map = {str(k): v for k, v in mapping.items()}
    out = df.copy()
    out[column] = out[column].map(
        lambda v: v if pd.isna(v) else str_map.get(str(v), v)
    )
    return out


def format_numeric(df, column, decimals=2, mode="fixed"):
    """Format numbers as fixed decimals, percentages or scientific notation strings."""
    check_column(df, column, numeric=True)
    if mode not in NUMBER_MODES:
        raise ValueError("数值格式化模式无效")
    if not isinstance(decimals, int) or not 0 <= decimals <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间")

    def _fmt(value):
        if pd.isna(value):
            return None
        if mode == "percent":
            return f"{value * 100:.{decimals}f}%"
        if mode == "scientific":
            return f"{value:.{decimals}e}"
        return f"{value:.{decimals}f}"

    out = df.copy()
    out[column] = df[column].map(_fmt)
    return out


def standardize_dates(df, column, include_time=False):
    """Standardize a date field to ISO 8601. Unparseable values are kept unchanged."""
    check_column(df, column)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    fmt = "%Y-%m-%dT%H:%M:%S" if include_time else "%Y-%m-%d"
    text = parsed.dt.strftime(fmt)
    out = df.copy()
    out[column] = text.where(parsed.notna(), df[column])
    return out


def process_strings(df, column, mode):
    """String processing: case conversion, space removal, special character filtering."""
    check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效")

    def _conv(value):
        if pd.isna(value):
            return value
        text = str(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "trim":
            return text.strip()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^\w\s]", "", text)

    out = df.copy()
    out[column] = df[column].map(_conv)
    return out


def apply_format_rules(df, rules):
    """Apply configured formatting rules. Each rule is (kind, column, params)."""
    result = df.copy()
    for kind, column, params in rules:
        if column not in result.columns:
            continue
        if kind == RULE_ENUM:
            result = replace_enum_values(result, column, params["mapping"])
        elif kind == RULE_NUMBER:
            result = format_numeric(result, column, params["decimals"], params["mode"])
        elif kind == RULE_DATE:
            result = standardize_dates(result, column, params["include_time"])
        elif kind == RULE_STRING:
            result = process_strings(result, column, params["mode"])
    return result


# ---------------------------------------------------------------------------
# Missing values and outliers
# ---------------------------------------------------------------------------

def missing_summary(df):
    """Record-level missing value statistics (no per-field statistics)."""
    total = len(df)
    missing_per_row = df.isna().sum(axis=1)
    with_missing = int((missing_per_row > 0).sum())
    distribution = {
        int(k): int(v) for k, v in missing_per_row.value_counts().sort_index().items()
    }
    return {
        "总记录数": total,
        "含缺失值记录数": with_missing,
        "完整记录数": total - with_missing,
        "含缺失值记录比例": round(with_missing / total, 4) if total else 0.0,
        "各记录缺失字段数分布": distribution,
    }


def delete_missing_rows(df):
    """Delete records containing any missing value."""
    return df.dropna().reset_index(drop=True)


def _parse_fill_method(method):
    """Return ('stat', name) or ('value', number) for a fill method string."""
    if isinstance(method, (int, float)) and not isinstance(method, bool):
        return "value", float(method)
    text = str(method).strip()
    lowered = text.lower()
    if lowered in _FILL_ALIASES:
        return "stat", _FILL_ALIASES[lowered]
    if lowered.startswith("custom"):
        raw = text[len("custom"):].lstrip(":=： ").strip()
        try:
            return "value", float(raw)
        except ValueError as exc:
            raise ValueError("自定义填充值必须为数值") from exc
    try:
        return "value", float(text)
    except ValueError:
        pass
    raise ValueError("不支持的填充方法，可选: mean, median, mode, custom:<数值>")


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a numerical column.

    method: 'mean', 'median', 'mode', or 'custom:<number>'.
    Returns the filled DataFrame.
    """
    check_column(df, column)
    if not pd.api.types.is_numeric_dtype(df[column]) or pd.api.types.is_bool_dtype(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值字段，缺失值填充仅适用于数值字段")
    kind, payload = _parse_fill_method(method)
    series = df[column]
    if kind == "value":
        value = payload
    elif payload == "mean":
        value = series.mean()
    elif payload == "median":
        value = series.median()
    else:
        value = most_frequent(series)
        if value is None:
            raise ValueError("该字段没有可用的众数")
    if pd.isna(value):
        raise ValueError("无法计算填充值（字段可能全部缺失）")
    out = df.copy()
    out[column] = series.fillna(value)
    return out


def handle_outliers(df, column, action):
    """Handle IQR outliers: 'mark' (flag column), 'replace' (clip to bounds), 'remove'."""
    check_column(df, column, numeric=True)
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式无效")
    lower, upper = iqr_bounds(df[column])
    series = df[column]
    mask = (series < lower) | (series > upper)
    if action == "mark":
        out = df.copy()
        out[f"{column}_是否异常"] = mask
        return out
    if action == "replace":
        out = df.copy()
        out[column] = series.clip(lower, upper)
        return out
    return df[~mask].reset_index(drop=True)

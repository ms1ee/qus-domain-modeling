"""Data formatting, missing value handling and outlier handling utilities."""

import re
import warnings

import pandas as pd

from src import analysis

NUMERIC_FORMAT_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "remove_spaces", "filter_special")
FILL_METHODS = ("mean", "median", "mode")
CUSTOM_PREFIX = "custom:"

_SPECIAL_CHARS = re.compile(r"[^\w\s]")
_SPACES = re.compile(r"\s+")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")


def _check_numeric(df, column):
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_bool_dtype(series) or not pd.api.types.is_numeric_dtype(series):
        raise ValueError(f"字段 '{column}' 不是数值型字段，该操作仅适用于数值字段")


def _numeric_series(df, column):
    """Return the column as a numeric Series. Text columns holding only numbers are converted."""
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_bool_dtype(series):
        raise ValueError(f"字段 '{column}' 不是数值型字段，该操作仅适用于数值字段")
    if pd.api.types.is_numeric_dtype(series):
        return series
    coerced = pd.to_numeric(series, errors="coerce")
    if coerced.notna().sum() < series.notna().sum():
        raise ValueError(f"字段 '{column}' 不是数值型字段，该操作仅适用于数值字段")
    return coerced


def _mode_first_occurrence(series):
    """Most frequent non-missing value; ties are resolved by first appearance in the data."""
    counts = {}
    for value in series.dropna().tolist():
        counts[value] = counts.get(value, 0) + 1
    if not counts:
        return float("nan")
    # dict preserves first-appearance order; max() returns the first maximal key.
    return max(counts, key=lambda k: counts[k])


# ---------------------------------------------------------------- missing values

def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column.

    method: "mean", "median", "mode", or "custom:<number>" (e.g. "custom:0").
    "mode" works on any field type (text, categorical or numerical).
    "mean", "median" and "custom:" require a numerical field.
    Returns the filled DataFrame (a new object; the input is not modified).
    """
    method = str(method).strip()
    if method == "mode":
        _check_column(df, column)
        value = _mode_first_occurrence(df[column])
        if pd.isna(value):
            raise ValueError("无法计算填充值（该字段没有有效数据）")
        out = df.copy()
        out[column] = df[column].fillna(value)
        return out

    series = _numeric_series(df, column)
    if method == "mean":
        value = series.mean()
    elif method == "median":
        value = series.median()
    elif method.startswith(CUSTOM_PREFIX):
        raw = method[len(CUSTOM_PREFIX):].strip()
        try:
            value = float(raw)
        except ValueError as exc:
            raise ValueError("自定义填充值必须是数字") from exc
    else:
        raise ValueError(f"不支持的填充方法：{method}")
    if pd.isna(value):
        raise ValueError("无法计算填充值（该字段没有有效数据）")
    out = df.copy()
    out[column] = series.fillna(value)
    return out


def drop_missing_rows(df, columns=None):
    """Delete records containing missing values (in `columns`, or in any column)."""
    if columns:
        for c in columns:
            _check_column(df, c)
    return df.dropna(subset=columns if columns else None).copy()


def missing_summary(df):
    """Record-level missing value statistics."""
    total = len(df)
    with_missing = int(df.isna().any(axis=1).sum())
    complete = total - with_missing
    ratio = with_missing / total if total else 0.0
    return {
        "total_records": total,
        "records_with_missing": with_missing,
        "complete_records": complete,
        "missing_record_ratio": ratio,
    }


# ---------------------------------------------------------------- enum mapping

def parse_mapping_text(text):
    """Parse 'key=value' pairs separated by ';' (or '；') into a dict."""
    mapping = {}
    for part in re.split(r"[;；]", text):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射格式错误：'{part}'，应为 原值=新值")
        key, value = part.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"映射格式错误：'{part}' 的原值不能为空")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("映射内容不能为空")
    return mapping


def apply_enum_mapping(df, column, mapping):
    """Replace enumerated values of `column` according to `mapping` (str -> str)."""
    _check_column(df, column)
    out = df.copy()

    def _replace(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value), value)

    out[column] = out[column].map(_replace)
    return out


# ---------------------------------------------------------------- numeric format

def format_numeric(df, columns, mode, decimals=2):
    """Numerical formatting.

    mode "decimal": round to `decimals` places (numeric result)
    mode "percent": text such as "12.35%"
    mode "scientific": text such as "1.23e+04"
    """
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError("数值格式只能是 decimal、percent 或 scientific")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 10:
        raise ValueError("小数位数必须是 0 到 10 之间的整数")
    out = df.copy()
    for col in columns:
        _check_numeric(out, col)
        values = out[col].astype(float)
        if mode == "decimal":
            out[col] = values.round(decimals)
        elif mode == "percent":
            out[col] = values.map(
                lambda v: None if pd.isna(v) else f"{v * 100:.{decimals}f}%"
            )
        else:
            out[col] = values.map(
                lambda v: None if pd.isna(v) else f"{v:.{decimals}e}"
            )
    return out


# ---------------------------------------------------------------- dates

def standardize_dates(df, columns, input_format=None):
    """Convert date fields to ISO 8601 (YYYY-MM-DD). Unparseable values are kept unchanged."""
    out = df.copy()
    for col in columns:
        _check_column(out, col)
        original = out[col]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                if input_format:
                    parsed = pd.to_datetime(original, format=input_format, errors="coerce")
                else:
                    parsed = pd.to_datetime(original, errors="coerce")
            except (ValueError, TypeError) as exc:
                raise ValueError(f"日期格式不匹配：{exc}") from exc
        iso = parsed.dt.strftime("%Y-%m-%d")
        out[col] = [
            i if ok else o
            for i, ok, o in zip(iso, parsed.notna(), original)
        ]
    return out


# ---------------------------------------------------------------- strings

def process_strings(df, columns, mode):
    """String processing: upper, lower, title, remove_spaces, filter_special."""
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效")
    funcs = {
        "upper": str.upper,
        "lower": str.lower,
        "title": str.title,
        "remove_spaces": lambda s: _SPACES.sub("", s),
        "filter_special": lambda s: _SPECIAL_CHARS.sub("", s),
    }
    func = funcs[mode]
    out = df.copy()
    for col in columns:
        _check_column(out, col)
        out[col] = [v if pd.isna(v) else func(str(v)) for v in out[col]]
    return out


# ---------------------------------------------------------------- outliers

def handle_outliers(df, column, action="mark"):
    """Handle IQR outliers.

    action "mark": add boolean column f"{column}_is_outlier".
    action "replace": clip outliers to the IQR bounds.
    """
    _check_numeric(df, column)
    lower, upper = analysis.iqr_bounds(df[column])
    out = df.copy()
    mask = (out[column] < lower) | (out[column] > upper)
    if action == "mark":
        out[f"{column}_is_outlier"] = mask.astype(bool)
    elif action == "replace":
        out[column] = out[column].clip(lower=lower, upper=upper)
    else:
        raise ValueError("异常值处理方式只能是 mark 或 replace")
    return out


# ---------------------------------------------------------------- rules

def apply_format_rules(df, rules):
    """Apply a configured set of formatting rules.

    rules keys (all optional):
      "enum":    {column: {original: new}}
      "numeric": {"columns": [...], "mode": str, "decimals": int}
      "date":    {"columns": [...], "input_format": str or None}
      "string":  {"columns": [...], "mode": str}
    """
    out = df.copy()
    for col, mapping in (rules.get("enum") or {}).items():
        if col in out.columns:
            out = apply_enum_mapping(out, col, mapping)
    num = rules.get("numeric")
    if num and num.get("columns"):
        out = format_numeric(out, num["columns"], num.get("mode", "decimal"), num.get("decimals", 2))
    date = rules.get("date")
    if date and date.get("columns"):
        out = standardize_dates(out, date["columns"], date.get("input_format"))
    string = rules.get("string")
    if string and string.get("columns"):
        out = process_strings(out, string["columns"], string.get("mode", "upper"))
    return out

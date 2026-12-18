"""Data format operations, formatting rules and cleaning operations."""
import re
import warnings
from datetime import datetime

import pandas as pd

import analysis
from data_io import detect_data_type
from models import FormattingRule

QUALIFIER_MODES = {
    "none": "不加文本标记",
    "all": "全部加双引号",
    "minimal": "仅必要时加双引号",
    "non_numeric": "非数值加双引号",
}

STRING_MODES = {
    "upper": "转换为大写",
    "lower": "转换为小写",
    "title": "首字母大写",
    "trim": "去除首尾空格",
    "remove_spaces": "去除所有空格",
    "remove_special": "过滤特殊字符",
}

DATE_ISO_FORMAT = "%Y-%m-%d"


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _to_text(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def detect_delimiter(series: pd.Series):
    """Automatically recognise the most frequent delimiter (comma/semicolon/space/Tab).
    Returns None when no delimiter is found."""
    texts = series.dropna().astype(str)
    best, best_score = None, 0
    for d in (",", ";", " ", "\t"):
        score = int(sum(t.count(d) for t in texts))
        if score > best_score:
            best, best_score = d, score
    return best


def apply_text_qualifier(text: str, mode: str, delimiters: str = "") -> str:
    """Wrap text in double quotes according to the quoting mode."""
    if mode == "none":
        return text
    if mode == "all":
        need = True
    elif mode == "non_numeric":
        need = not re.fullmatch(r"[+-]?\d+(\.\d+)?", text.strip())
    elif mode == "minimal":
        special = ['"', "\n", "\r"] + [c for c in delimiters if c]
        need = any(c in text for c in special)
    else:
        raise ValueError("不支持的文本标记模式。")
    if not need:
        return text
    return '"' + text.replace('"', '""') + '"'


def row_to_column(df: pd.DataFrame, key_column: str, value_column: str, connector: str = ", ",
                  prefix: str = "", suffix: str = "", qualifier: str = "none") -> pd.DataFrame:
    """Row-to-column conversion: rows sharing the same key are merged into one row whose
    value cell contains all their values joined by the connector."""
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合关键字段与值字段不能相同。")
    records = []
    for key, group in df[[key_column, value_column]].dropna(subset=[key_column]).groupby(
            key_column, sort=False):
        items = []
        for v in group[value_column]:
            if pd.isna(v):
                continue
            text = f"{prefix}{_to_text(v)}{suffix}"
            items.append(apply_text_qualifier(text, qualifier, connector))
        records.append({key_column: key, value_column: connector.join(items)})
    return pd.DataFrame(records, columns=[key_column, value_column])


def column_to_row(df: pd.DataFrame, column: str, delimiter=None, prefix: str = "",
                  suffix: str = "", qualifier: str = "none") -> pd.DataFrame:
    """Column-to-row conversion: split each cell by the delimiter into separate rows.
    When delimiter is None it is detected automatically."""
    _check_column(df, column)
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
    records = []
    for _, row in df.iterrows():
        value = row[column]
        if pd.isna(value):
            continue
        text = _to_text(value)
        if delimiter:
            parts = [p.strip() for p in text.split(delimiter)]
        else:
            parts = [text.strip()]
        for part in parts:
            if part == "":
                continue
            rec = {c: row[c] for c in df.columns}
            rec[column] = apply_text_qualifier(f"{prefix}{part}{suffix}", qualifier, delimiter or "")
            records.append(rec)
    return pd.DataFrame(records, columns=df.columns)


def replace_enum_values(df: pd.DataFrame, column: str, mapping: dict) -> pd.DataFrame:
    """Replace enumerated values according to a key-value mapping."""
    _check_column(df, column)
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else mapping.get(str(v), v))
    return result


def _to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def format_numeric(df: pd.DataFrame, column: str, decimal_places: int = 2,
                   number_format: str = "fixed") -> pd.DataFrame:
    """Numerical formatting: 'fixed', 'percent' or 'scientific'."""
    _check_column(df, column)
    if number_format not in ("fixed", "percent", "scientific"):
        raise ValueError("不支持的数值格式。")
    result = df.copy()

    def _fmt(v):
        f = _to_float(v)
        if f is None or pd.isna(f):
            return v
        if number_format == "fixed":
            return round(f, decimal_places)
        if number_format == "percent":
            return f"{f * 100:.{decimal_places}f}%"
        return f"{f:.{decimal_places}e}"

    result[column] = result[column].map(_fmt)
    return result


def validate_date_format(date_format: str) -> None:
    """Raise ValueError if the date format pattern is invalid."""
    try:
        datetime(2000, 1, 1).strftime(date_format)
    except (ValueError, TypeError) as exc:
        raise ValueError("日期格式无效。") from exc
    if not date_format.strip():
        raise ValueError("日期格式不能为空。")


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = DATE_ISO_FORMAT) -> pd.DataFrame:
    """Standardize date values to the given format (default ISO 8601 date)."""
    _check_column(df, column)
    validate_date_format(date_format)
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    result[column] = formatted.where(parsed.notna(), result[column])
    return result


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal, special character filtering."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("不支持的字符串处理模式。")

    def _proc(v):
        if pd.isna(v):
            return v
        t = str(v)
        if mode == "upper":
            return t.upper()
        if mode == "lower":
            return t.lower()
        if mode == "title":
            return t.title()
        if mode == "trim":
            return t.strip()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", t)
        return re.sub(r"[^\w\s]", "", t).strip()

    result = df.copy()
    result[column] = result[column].map(_proc)
    return result


def apply_formatting_rules(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """Apply a FormattingRule to all columns according to their detected types."""
    result = df.copy()
    types = {c: detect_data_type(df[c]) for c in df.columns}
    for col in df.columns:
        dtype = types[col]
        if dtype == "numerical" and (rule.decimal_places is not None or rule.number_format):
            dp = rule.decimal_places if rule.decimal_places is not None else 2
            result = format_numeric(result, col, dp, rule.number_format or "fixed")
        elif dtype == "date" and rule.date_format:
            result = standardize_dates(result, col, rule.date_format)
        elif dtype == "categorical" and rule.string_processing_mode:
            result = process_strings(result, col, rule.string_processing_mode)
    return result


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column.
    method: 'mean', 'median', 'mode', 'ffill', 'bfill', 'zero', 'constant:<value>', or 'drop'
    (drop removes rows whose value in the column is missing).
    Returns the filled DataFrame."""
    _check_column(df, column)
    result = df.copy()
    s = result[column]
    if method in ("ffill", "bfill"):
        result[column] = s.ffill() if method == "ffill" else s.bfill()
        return result
    if method == "drop":
        return result.dropna(subset=[column]).reset_index(drop=True)
    if method in ("mean", "median"):
        if not pd.api.types.is_numeric_dtype(s):
            raise ValueError("该字段不是数值型，无法使用均值或中位数填充。")
        fill = s.mean() if method == "mean" else s.median()
    elif method == "mode":
        modes = s.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用的众数。")
        fill = modes.iloc[0]
    elif method == "zero":
        if not pd.api.types.is_numeric_dtype(s):
            raise ValueError("该字段不是数值型，无法填充0。")
        fill = 0
    elif isinstance(method, str) and method.startswith("constant:"):
        text = method[len("constant:"):]
        if pd.api.types.is_numeric_dtype(s):
            try:
                fill = float(text)
            except ValueError as exc:
                raise ValueError("数值型字段的填充常量必须是数字。") from exc
        else:
            fill = text
    else:
        raise ValueError("不支持的缺失值填充方式。")
    result[column] = s.fillna(fill)
    return result


def missing_statistics(df: pd.DataFrame) -> dict:
    """Missing value statistics by field and by record."""
    total_cells = int(df.size)
    total_missing = int(df.isna().sum().sum())
    by_field = pd.DataFrame({
        "字段": [str(c) for c in df.columns],
        "缺失数量": df.isna().sum().values.astype(int),
        "缺失比例": df.isna().mean().values if len(df) else [0.0] * df.shape[1],
    })
    row_missing = df.isna().sum(axis=1)
    counts = row_missing.value_counts().sort_index()
    by_record = pd.DataFrame({
        "缺失字段数": counts.index.astype(int),
        "记录数": counts.values.astype(int),
    })
    return {
        "by_field": by_field,
        "by_record": by_record,
        "total_missing": total_missing,
        "total_proportion": total_missing / total_cells if total_cells else 0.0,
        "complete_records": int((row_missing == 0).sum()),
        "record_count": int(len(df)),
    }


def delete_missing_rows(df: pd.DataFrame, columns=None) -> pd.DataFrame:
    """Delete records containing missing values in the given columns (all columns if None)."""
    if columns:
        for c in columns:
            _check_column(df, c)
    return df.dropna(subset=columns).reset_index(drop=True)


def handle_outliers(df: pd.DataFrame, column: str, handling: str = "mark",
                    method: str = "iqr", zscore_threshold: float = 3.0) -> pd.DataFrame:
    """Outlier handling: 'mark' (add a flag column), 'clip' (replace with bounds), 'remove'."""
    _check_column(df, column)
    if not pd.api.types.is_numeric_dtype(pd.to_numeric(df[column], errors="coerce")):
        raise ValueError("异常值处理仅适用于数值型字段。")
    lower, upper = analysis.outlier_bounds(df, column, method, zscore_threshold)
    mask = analysis.outlier_mask(df, column, method, zscore_threshold)
    result = df.copy()
    if handling == "mark":
        result[f"{column}_异常标记"] = mask.values
        return result
    if handling == "clip":
        s = pd.to_numeric(result[column], errors="coerce")
        result[column] = s.clip(lower=lower, upper=upper)
        return result
    if handling == "remove":
        return result[~mask.values].reset_index(drop=True)
    raise ValueError("不支持的异常值处理方式。")

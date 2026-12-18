"""Data format operations: row/column transformation, enum replacement and formatting rules."""
import os
import re
import warnings
from datetime import datetime

import pandas as pd

from src.analysis import ensure_numeric

AUTO_DELIMITER_PRIORITY = [",", ";", "\t", " "]
TEXT_MARK_OPTIONS = ("none", "single", "double")
NUMERIC_MODES = ("fixed", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")
_SPECIAL_CHAR_PATTERN = re.compile(r"[^\w\u4e00-\u9fff\s]")


def _check_columns(df: pd.DataFrame, *columns) -> None:
    for column in columns:
        if column not in df.columns:
            raise ValueError(f"字段 '{column}' 不存在")


def _validate_mark(mode: str) -> None:
    if mode not in TEXT_MARK_OPTIONS:
        raise ValueError(f"不支持的文本标记方式：{mode}")


def apply_text_mark(text: str, mode: str) -> str:
    _validate_mark(mode)
    if mode == "single":
        return f"'{text}'"
    if mode == "double":
        return f'"{text}"'
    return text


def detect_delimiter(series: pd.Series):
    """Automatically recognise the most common delimiter among comma/semicolon/tab/space."""
    sample = series.dropna().astype(str).head(500)
    if sample.empty:
        return None
    best, best_ratio = None, 0.0
    for delim in AUTO_DELIMITER_PRIORITY:
        ratio = float(sample.str.contains(delim, regex=False).mean())
        if ratio > best_ratio:
            best, best_ratio = delim, ratio
    return best


def row_to_column(df: pd.DataFrame, key_column, value_column, connector: str = ",",
                  prefix: str = "", suffix: str = "", text_mark: str = "none") -> pd.DataFrame:
    """Group rows by key and join the values into one cell per key."""
    _check_columns(df, key_column, value_column)
    if key_column == value_column:
        raise ValueError("聚合键与值字段不能是同一个字段")
    _validate_mark(text_mark)
    subset = df[[key_column, value_column]].dropna(subset=[key_column])
    records = []
    for key, group in subset.groupby(key_column, sort=False):
        items = [apply_text_mark(f"{prefix}{v}{suffix}", text_mark)
                 for v in group[value_column].dropna()]
        records.append({key_column: key, value_column: connector.join(items)})
    return pd.DataFrame(records, columns=[key_column, value_column])


def column_to_row(df: pd.DataFrame, column, delimiter=None, prefix: str = "",
                  suffix: str = "", text_mark: str = "none") -> pd.DataFrame:
    """Split the values of a column by delimiter into separate rows."""
    _check_columns(df, column)
    _validate_mark(text_mark)
    if delimiter is None:
        delimiter = detect_delimiter(df[column]) or ","
    records = []
    for record in df.to_dict("records"):
        value = record[column]
        if pd.isna(value):
            records.append(record)
            continue
        text = str(value)
        if delimiter.isspace():
            parts = text.split()
        else:
            parts = [p.strip() for p in text.split(delimiter)]
        parts = [p for p in parts if p != ""]
        if not parts:
            records.append(record)
            continue
        for part in parts:
            new_record = dict(record)
            new_record[column] = apply_text_mark(f"{prefix}{part}{suffix}", text_mark)
            records.append(new_record)
    return pd.DataFrame(records, columns=df.columns)


def _norm_key(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def load_mapping_file(path: str) -> dict:
    """Load a key-value mapping table: first column original value, second column new value."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 .csv、.xlsx、.xls 格式")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new)
    if not mapping:
        raise ValueError("映射表中没有有效的映射规则")
    return mapping


def replace_enum_values(df: pd.DataFrame, column, mapping: dict) -> pd.DataFrame:
    _check_columns(df, column)
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else mapping.get(_norm_key(v), v)
    )
    return result


def format_numeric(df: pd.DataFrame, columns: list, decimals: int = 2, mode: str = "fixed") -> pd.DataFrame:
    """Numeric formatting: fixed decimals, percentage, or scientific notation."""
    if mode not in NUMERIC_MODES:
        raise ValueError("数值格式类型无效")
    if not isinstance(decimals, int) or not 0 <= decimals <= 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数")
    _check_columns(df, *columns)
    result = df.copy()
    for column in columns:
        numeric = ensure_numeric(df, column)
        if numeric.isna().sum() > df[column].isna().sum():
            raise ValueError(f"字段 '{column}' 包含非数值内容")
        if mode == "fixed":
            result[column] = numeric.round(decimals)
        elif mode == "percent":
            result[column] = numeric.map(
                lambda v: v if pd.isna(v) else f"{v * 100:.{decimals}f}%")
        else:
            result[column] = numeric.map(
                lambda v: v if pd.isna(v) else f"{v:.{decimals}e}")
    return result


def standardize_dates(df: pd.DataFrame, column, fmt: str = "ISO") -> pd.DataFrame:
    """Standardise date values to ISO 8601 ('ISO') or to a custom strftime format."""
    _check_columns(df, column)
    result = df.copy()
    original = result[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    if original.notna().any() and parsed.notna().sum() == 0:
        raise ValueError(f"字段 '{column}' 无法识别为日期")
    if fmt.upper() == "ISO":
        times = parsed.dropna()
        has_time = bool(((times - times.dt.normalize()) != pd.Timedelta(0)).any()) if len(times) else False
        pattern = "%Y-%m-%dT%H:%M:%S" if has_time else "%Y-%m-%d"
    else:
        try:
            datetime(2000, 1, 1, 0, 0, 0).strftime(fmt)
        except ValueError as exc:
            raise ValueError("日期格式无效") from exc
        pattern = fmt
    formatted = parsed.dt.strftime(pattern)
    result[column] = formatted.where(parsed.notna(), original)
    return result


def process_strings(df: pd.DataFrame, column, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal, special character filtering."""
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式无效")
    _check_columns(df, column)

    def transform(value):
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
        return _SPECIAL_CHAR_PATTERN.sub("", text)

    result = df.copy()
    result[column] = result[column].map(lambda v: v if pd.isna(v) else transform(v))
    return result


def apply_format_rules(df: pd.DataFrame, rules: list) -> pd.DataFrame:
    """Apply a list of stored formatting rules in order."""
    result = df.copy()
    for rule in rules:
        rtype = rule.get("type")
        if rtype == "enum":
            result = replace_enum_values(result, rule["column"], rule["mapping"])
        elif rtype == "numeric":
            result = format_numeric(result, rule["columns"], rule["decimals"], rule["mode"])
        elif rtype == "date":
            result = standardize_dates(result, rule["column"], rule["fmt"])
        elif rtype == "string":
            result = process_strings(result, rule["column"], rule["mode"])
        else:
            raise ValueError(f"未知的格式规则类型：{rtype}")
    return result


def describe_rule(rule: dict) -> str:
    rtype = rule.get("type")
    if rtype == "enum":
        return f"枚举替换 字段={rule['column']} 映射条数={len(rule['mapping'])}"
    if rtype == "numeric":
        names = {"fixed": "固定小数位", "percent": "百分比", "scientific": "科学计数法"}
        return (f"数值格式化 字段={','.join(map(str, rule['columns']))} "
                f"小数位={rule['decimals']} 方式={names.get(rule['mode'], rule['mode'])}")
    if rtype == "date":
        return f"日期标准化 字段={rule['column']} 格式={rule['fmt']}"
    if rtype == "string":
        return f"字符串处理 字段={rule['column']} 方式={rule['mode']}"
    return f"未知规则 {rule}"

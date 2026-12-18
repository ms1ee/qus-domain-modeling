"""Data format operations, formatting rules and data cleaning functions."""

import re
import warnings

import pandas as pd

from src import analysis, data_io

DELIMITER_CHARS = {"comma": ",", "semicolon": ";", "space": " ", "tab": "\t"}
QUALIFIER_CHARS = {"none": ("", ""), "singleQuote": ("'", "'"), "doubleQuote": ('"', '"')}
STRING_MODES = ("upperCase", "lowerCase", "titleCase", "trimSpaces", "filterSpecialChars")
NUMBER_FORMATS = ("decimal", "percentage", "scientific")
ISO_DATE_FORMAT = "%Y-%m-%d"
_SPECIAL_CHARS = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff\s]")
_FULLWIDTH_MAP = str.maketrans({"，": ",", "；": ";", "\u3000": " "})


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


# ---------------------------------------------------------------- cleaning

def handle_missing_values_fill(df, column, method):
    """Handle missing values of `column`.

    method:
      'delete'  -> drop records whose `column` is missing
      'mean' / 'median' / 'mode' -> fill with statistic (mode: first mode)
      'ffill' / 'bfill' -> forward / backward fill
      'zero'    -> fill with 0 (numerical fields)
      any other text -> used as literal fill value (converted to number for numerical fields)
    Returns the processed DataFrame.
    """
    _check_column(df, column)
    key = str(method).strip()
    lowered = key.lower()
    result = df.copy()
    series = result[column]

    if lowered == "delete":
        return result.dropna(subset=[column]).reset_index(drop=True)
    if lowered == "ffill":
        result[column] = series.ffill()
        return result
    if lowered == "bfill":
        result[column] = series.bfill()
        return result

    is_numeric = pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)
    if lowered in ("mean", "median"):
        if not is_numeric:
            raise ValueError("均值与中位数填充仅适用于数值型字段。")
        value = series.mean() if lowered == "mean" else series.median()
    elif lowered == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用的众数。")
        value = modes.iloc[0]
    elif lowered == "zero":
        if not is_numeric:
            raise ValueError("填充 0 仅适用于数值型字段。")
        value = 0
    else:
        if key == "":
            raise ValueError("填充值不能为空。")
        value = key
        if is_numeric:
            try:
                value = float(key)
            except ValueError as exc:
                raise ValueError("数值型字段的填充值必须为数字。") from exc

    if pd.isna(value):
        raise ValueError("该字段没有有效数据，无法计算填充值。")
    result[column] = series.fillna(value)
    return result


def missing_value_statistics(df):
    """Return (by_field DataFrame, by_record dict) of missing value statistics."""
    missing_counts = df.isna().sum()
    by_field = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数量": [int(v) for v in missing_counts.values],
        "缺失比例": [round(float(v), 4) for v in df.isna().mean().values],
    }, columns=["字段名", "缺失数量", "缺失比例"])
    row_missing = df.isna().sum(axis=1)
    total_rows = len(df)
    by_record = {
        "存在缺失值的记录数": int((row_missing > 0).sum()),
        "记录缺失比例": round(float((row_missing > 0).mean()), 4) if total_rows else 0.0,
        "缺失单元格总数": int(df.isna().sum().sum()),
    }
    return by_field, by_record


def handle_outliers(df, column, method="IQR", handling="mark", threshold=None):
    """Detect and handle outliers of a numerical field.

    method: 'IQR' (threshold = k factor, default 1.5) or 'ZScore' (threshold, default 3).
    handling: 'mark' adds boolean column '<column>_是否异常';
              'replace' clips outliers to the boundary values.
    """
    _check_column(df, column)
    method_key = str(method).strip().lower()
    numeric = pd.to_numeric(df[column], errors="coerce")
    if method_key == "iqr":
        k = 1.5 if threshold is None else float(threshold)
        lower, upper = analysis.iqr_bounds(df, column, k=k)
    elif method_key == "zscore":
        t = 3.0 if threshold is None else float(threshold)
        lower, upper = analysis.zscore_bounds(df, column, threshold=t)
    else:
        raise ValueError("异常值检测方法仅支持 IQR 或 ZScore。")

    mask = (numeric < lower) | (numeric > upper)
    result = df.copy()
    handling_key = str(handling).strip().lower()
    if handling_key == "mark":
        result[f"{column}_是否异常"] = mask.astype(bool)
    elif handling_key == "replace":
        result[column] = numeric.clip(lower, upper)
    else:
        raise ValueError("异常值处理方式仅支持 mark（标记）或 replace（替换）。")
    return result


def add_zscore_column(df, column):
    """Append a Z-score normalized column named '<column>_zscore'."""
    _check_column(df, column)
    result = df.copy()
    result[f"{column}_zscore"] = analysis.zscore_normalize(df, column)
    return result


# ---------------------------------------------------------------- formatting

def format_numeric(df, column, decimal_places=2, number_format="decimal"):
    """Format a numerical column: decimal rounding, percentage or scientific notation."""
    _check_column(df, column)
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数值格式仅支持 decimal、percentage、scientific。")
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数。")
    numeric = pd.to_numeric(df[column], errors="coerce")
    result = df.copy()
    if number_format == "decimal":
        result[column] = numeric.round(decimal_places)
    elif number_format == "percentage":
        result[column] = numeric.map(
            lambda v: None if pd.isna(v) else f"{v * 100:.{decimal_places}f}%"
        )
    else:
        result[column] = numeric.map(
            lambda v: None if pd.isna(v) else f"{v:.{decimal_places}e}"
        )
    return result


def standardize_dates(df, column, date_format=ISO_DATE_FORMAT):
    """Standardize a date column to the given strftime format (default ISO 8601 date)."""
    _check_column(df, column)
    if not date_format:
        raise ValueError("日期格式不能为空。")
    try:
        pd.Timestamp("2024-01-02").strftime(date_format)
    except ValueError as exc:
        raise ValueError(f"日期格式无效：{exc}") from exc
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    result = df.copy()
    result[column] = parsed.dt.strftime(date_format)
    return result


def process_strings(df, column, mode):
    """String processing: upperCase, lowerCase, titleCase, trimSpaces, filterSpecialChars."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效。")
    text = df[column].map(lambda v: v if pd.isna(v) else str(v))
    if mode == "upperCase":
        output = text.str.upper()
    elif mode == "lowerCase":
        output = text.str.lower()
    elif mode == "titleCase":
        output = text.str.title()
    elif mode == "trimSpaces":
        output = text.str.replace(r"\s+", " ", regex=True).str.strip()
    else:
        output = text.str.replace(_SPECIAL_CHARS, "", regex=True)
    result = df.copy()
    result[column] = output
    return result


def apply_formatting_rule(df, rules):
    """Apply a list of formatting rule dicts in order.

    Rule dict forms:
      {"op": "number", "column", "decimal_places", "number_format"}
      {"op": "date", "column", "date_format"}
      {"op": "string", "column", "mode"}
    """
    result = df
    for rule in rules or []:
        op = rule.get("op")
        column = rule.get("column")
        if op == "number":
            result = format_numeric(result, column,
                                    rule.get("decimal_places", 2),
                                    rule.get("number_format", "decimal"))
        elif op == "date":
            result = standardize_dates(result, column, rule.get("date_format", ISO_DATE_FORMAT))
        elif op == "string":
            result = process_strings(result, column, rule.get("mode"))
        else:
            raise ValueError("存在无法识别的格式化规则。")
    return result


def load_mapping_table(path):
    """Load a mapping file (first column source value, second column target value)."""
    table = data_io.load_table(path)
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、目标值。")
    keys = table.iloc[:, 0].map(lambda v: "" if pd.isna(v) else str(v).strip())
    values = table.iloc[:, 1].map(lambda v: "" if pd.isna(v) else str(v))
    mapping = {key: value for key, value in zip(keys, values) if key != ""}
    if not mapping:
        raise ValueError("映射表中没有有效的映射记录。")
    return mapping


def replace_enum_values(df, column, mapping):
    """Replace enumerated values of `column` using the key-value mapping."""
    _check_column(df, column)

    def replace(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result = df.copy()
    result[column] = df[column].map(replace)
    return result


# ---------------------------------------------------------------- row/column transformation

def detect_delimiter(series):
    """Automatically recognize the most frequent delimiter (comma/semicolon/space/tab)."""
    counts = {",": 0, ";": 0, " ": 0, "\t": 0}
    for value in series.dropna().astype(str).head(1000):
        text = value.translate(_FULLWIDTH_MAP)
        for char in counts:
            counts[char] += text.count(char)
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else None


def row_to_column(df, key_column, value_column, connector=", ", prefix="", suffix=""):
    """Row-to-column conversion: group rows by the key field and join the value field
    of each group with `connector`; each value is wrapped by prefix and suffix."""
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")

    def join_values(values):
        items = [f"{prefix}{value}{suffix}" for value in values if not pd.isna(value)]
        return connector.join(items)

    grouped = df.groupby(key_column, sort=False, dropna=False)[value_column].agg(join_values)
    return grouped.reset_index()


def column_to_row(df, column, delimiter=None, prefix="", suffix="",
                  qualifier="none", custom_qualifier=""):
    """Column-to-row conversion: split delimited cell values into separate rows.

    delimiter: None/'auto' for automatic recognition, or 'comma','semicolon','space','tab'.
    qualifier: 'none', 'singleQuote', 'doubleQuote' or 'custom' (uses custom_qualifier).
    Other columns are repeated for every generated row.
    """
    _check_column(df, column)
    if delimiter in (None, "", "auto"):
        delim = detect_delimiter(df[column])
    elif delimiter in DELIMITER_CHARS:
        delim = DELIMITER_CHARS[delimiter]
    else:
        raise ValueError("分隔符类型无效。")

    if qualifier == "custom":
        if not custom_qualifier:
            raise ValueError("自定义文本标记不能为空。")
        open_q = close_q = custom_qualifier
    elif qualifier in QUALIFIER_CHARS:
        open_q, close_q = QUALIFIER_CHARS[qualifier]
    else:
        raise ValueError("文本标记方式无效。")

    positions = []
    tokens = []
    for position, value in enumerate(df[column].tolist()):
        if pd.isna(value):
            continue
        text = str(value).translate(_FULLWIDTH_MAP)
        if delim is None:
            parts = [text]
        elif delim == " ":
            parts = text.split()
        else:
            parts = text.split(delim)
        for part in parts:
            part = part.strip()
            if part == "":
                continue
            positions.append(position)
            tokens.append(f"{open_q}{prefix}{part}{suffix}{close_q}")
    if not tokens:
        raise ValueError("未能拆分出任何有效数据。")
    result = df.iloc[positions].reset_index(drop=True)
    result[column] = tokens
    return result


# ---------------------------------------------------------------- missing values for export helpers

def clean_string_columns(df):
    """Return a copy where string cells are stripped of surrounding whitespace."""
    result = df.copy()
    for column in result.columns:
        if result[column].dtype == object:
            result[column] = result[column].map(
                lambda v: v.strip() if isinstance(v, str) else v
            )
    return result

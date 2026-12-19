"""Data formatting, row/column transformation, missing value and outlier handling.

Every public function returns a new DataFrame and never mutates its input.
"""
import re

import numpy as np
import pandas as pd

from analysis import iqr_bounds

DATE_FORMATS = {"iso_date": "%Y-%m-%d", "iso_datetime": "%Y-%m-%dT%H:%M:%S"}
TEXT_MARKS = {"single": "'", "double": '"', "none": ""}
NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "remove_spaces", "filter_special")
OUTLIER_MODES = ("mark", "cap", "nan")


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在")


def _check_numeric(df, column):
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_bool_dtype(series) or not pd.api.types.is_numeric_dtype(series):
        raise ValueError(f"字段 '{column}' 不是数值类型，该操作仅适用于数值字段")


# ---------------------------------------------------------------- missing values

def missing_record_statistics(df):
    """Missing value statistics at record (row) level."""
    total = int(len(df))
    with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    proportion = with_missing / total if total else 0.0
    return {
        "total_records": total,
        "records_with_missing": with_missing,
        "complete_records": total - with_missing,
        "missing_record_proportion": proportion,
    }


def delete_missing_values(df, columns=None):
    """Delete records containing missing values in the given columns (all columns if None)."""
    if columns:
        for column in columns:
            _check_column(df, column)
    return df.dropna(subset=columns if columns else None).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a field.

    method: 'mean', 'median' (numerical fields only), 'mode' (any field),
            or 'custom:<numeric value>' (numerical fields only).
    """
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    method_text = str(method).strip()
    if method_text == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError(f"字段 '{column}' 没有可用于计算众数的非缺失数据")
        value = modes.iloc[0]
    elif method_text == "mean":
        _check_numeric(df, column)
        value = series.mean()
    elif method_text == "median":
        _check_numeric(df, column)
        value = series.median()
    elif method_text.startswith("custom:"):
        _check_numeric(df, column)
        raw = method_text[len("custom:"):].strip()
        try:
            value = float(raw)
        except ValueError as exc:
            raise ValueError("自定义填充值必须是数值") from exc
    else:
        raise ValueError(f"不支持的填充方式: {method}")
    if pd.isna(value):
        raise ValueError(f"字段 '{column}' 没有可用于计算填充值的非缺失数据")
    result[column] = series.fillna(value)
    return result


# ---------------------------------------------------------------- outliers / z-score

def handle_outliers(df, column, mode="mark"):
    """Handle IQR outliers.

    mode: 'mark' adds a boolean column '<column>_is_outlier';
          'cap' replaces outliers with the IQR bounds;
          'nan' replaces outliers with missing values.
    """
    _check_numeric(df, column)
    if mode not in OUTLIER_MODES:
        raise ValueError(f"不支持的异常值处理方式: {mode}")
    result = df.copy()
    values = pd.to_numeric(result[column], errors="coerce")
    lower, upper = iqr_bounds(values)
    if pd.isna(lower):
        raise ValueError(f"字段 '{column}' 没有足够的非缺失数据计算IQR边界")
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    if mode == "mark":
        result[f"{column}_is_outlier"] = mask.to_numpy()
    elif mode == "cap":
        result[column] = values.clip(lower=lower, upper=upper)
    else:
        result.loc[mask.to_numpy(), column] = np.nan
    return result


def zscore_normalize(df, column, threshold=3.0):
    """Add '<column>_zscore' and a flag '<column>_zscore_outlier' where |z| > threshold."""
    _check_numeric(df, column)
    if threshold <= 0:
        raise ValueError("Z-score阈值必须大于 0")
    result = df.copy()
    values = result[column].astype(float)
    mean = values.mean()
    std = values.std(ddof=0)
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为0或数据不足，无法进行Z-score标准化")
    z_values = (values - mean) / std
    result[f"{column}_zscore"] = z_values
    result[f"{column}_zscore_outlier"] = (z_values.abs() > threshold).fillna(False).astype(bool)
    return result


# ---------------------------------------------------------------- formatting

def _mapping_lookup(value, mapping):
    if pd.isna(value):
        return value
    candidates = [str(value)]
    if isinstance(value, float) and value.is_integer():
        candidates.insert(0, str(int(value)))
    for candidate in candidates:
        if candidate in mapping:
            return mapping[candidate]
    return value


def replace_enum_values(df, column, mapping):
    """Replace enumerated values using a mapping {original: replacement}."""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射关系不能为空")
    normalized = {str(k): v for k, v in mapping.items()}
    result = df.copy()
    result[column] = result[column].map(lambda v: _mapping_lookup(v, normalized))
    return result


def format_numeric(df, column, decimals=2, number_format="decimal"):
    """Numerical formatting: decimal places, percentage or scientific notation."""
    _check_numeric(df, column)
    if number_format not in NUMBER_FORMATS:
        raise ValueError(f"不支持的数值格式: {number_format}")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 15:
        raise ValueError("小数位数必须是 0 到 15 之间的整数")
    result = df.copy()
    values = result[column].astype(float)
    if number_format == "decimal":
        result[column] = values.round(decimals)
    elif number_format == "percent":
        result[column] = values.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%")
    else:
        result[column] = values.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}e}")
    return result


def standardize_dates(df, column, date_format="iso_date"):
    """Standardize dates to ISO 8601. Unparseable values are kept unchanged."""
    _check_column(df, column)
    if date_format not in DATE_FORMATS:
        raise ValueError(f"不支持的日期格式: {date_format}")
    result = df.copy()
    original = result[column]
    parsed = pd.to_datetime(original, errors="coerce")
    formatted = parsed.dt.strftime(DATE_FORMATS[date_format])
    result[column] = formatted.where(parsed.notna(), original)
    return result


def _filter_special(text):
    return re.sub(r"[^\w\s]", "", text)


def process_strings(df, column, mode="upper"):
    """String processing: case conversion, space removal, special character filtering."""
    _check_column(df, column)
    functions = {
        "upper": str.upper,
        "lower": str.lower,
        "title": str.title,
        "remove_spaces": lambda t: re.sub(r"\s+", "", t),
        "filter_special": _filter_special,
    }
    if mode not in functions:
        raise ValueError(f"不支持的字符串处理方式: {mode}")
    func = functions[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: func(v) if isinstance(v, str) else v)
    return result


def apply_formatting_rules(df, rules):
    """Apply a list of recorded formatting rules (dicts with key 'op') in order."""
    result = df.copy()
    for rule in rules:
        op = rule.get("op")
        column = rule.get("column")
        if op == "enum":
            result = replace_enum_values(result, column, rule["mapping"])
        elif op == "number":
            result = format_numeric(result, column, rule["decimals"], rule["number_format"])
        elif op == "date":
            result = standardize_dates(result, column, rule["date_format"])
        elif op == "string":
            result = process_strings(result, column, rule["mode"])
        else:
            raise ValueError(f"未知的格式化规则: {op}")
    return result


# ---------------------------------------------------------------- row / column transformation

def row_to_column(df, key_column, value_column, delimiter=",", connector="",
                  prefix="", suffix=""):
    """Row-to-column conversion: group by key and aggregate values into one cell.

    Each value is wrapped with prefix/suffix; values are joined with
    delimiter + connector.
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合关键字段与值字段不能相同")
    separator = delimiter + connector
    mask = df[key_column].notna() & df[value_column].notna()
    work = df.loc[mask, [key_column, value_column]].copy()
    work["_item_"] = work[value_column].map(lambda v: f"{prefix}{v}{suffix}")
    grouped = work.groupby(key_column, sort=False)["_item_"].agg(
        lambda items: separator.join(items))
    result = grouped.reset_index().rename(columns={"_item_": value_column})
    return result


def column_to_row(df, key_column, value_column, prefix="", suffix="", mark="none"):
    """Column-to-row conversion (row-by-row mode).

    The comma-separated items of each value cell become separate rows.
    mark: 'single' (single quote), 'double' (double quote) or 'none'.
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合关键字段与值字段不能相同")
    if mark not in TEXT_MARKS:
        raise ValueError(f"不支持的文本标记方式: {mark}")
    text_mark = TEXT_MARKS[mark]
    records = []
    for key, value in zip(df[key_column], df[value_column]):
        if pd.isna(value):
            continue
        for item in str(value).split(","):
            item = item.strip()
            if not item:
                continue
            records.append({
                key_column: key,
                value_column: f"{prefix}{text_mark}{item}{text_mark}{suffix}",
            })
    return pd.DataFrame(records, columns=[key_column, value_column])

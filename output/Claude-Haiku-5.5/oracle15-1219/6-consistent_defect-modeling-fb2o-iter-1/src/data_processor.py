"""数据格式操作与内容处理模块：行列转换、值映射、格式化、日期与字符串处理、缺失值处理。"""
import re
import warnings

import numpy as np
import pandas as pd

from data_io import classify_field, is_blank_series, is_blank_value, to_numeric_series
from models import FormattingRule

FILL_METHODS = ("mean", "median", "mode")
TEXT_MARKING_CHARS = {"single": "'", "double": '"', "none": ""}
DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
PERCENT_DEFAULT_DP = 2
SCIENTIFIC_DEFAULT_DP = 2

STRING_FUNCS = {
    "upper": str.upper,
    "lower": str.lower,
    "title": str.title,
    "space": lambda text: re.sub(r"\s+", "", text),
    "special": lambda text: re.sub(r"[^\w\s]|_", "", text),
}


def _require_column(df: pd.DataFrame, column) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _require_numerical(df: pd.DataFrame, column) -> None:
    _require_column(df, column)
    if classify_field(df[column]) != "numerical":
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


def _missing_record_mask(df: pd.DataFrame) -> pd.Series:
    mask = pd.Series(False, index=df.index)
    for column in df.columns:
        mask = mask | is_blank_series(df[column])
    return mask


# ---------------------------------------------------------------- 缺失值处理

def handle_missing_values_fill(df, column, method):
    """填充缺失值，返回填充后的 DataFrame。

    mode：适用于任意字段（数值型、文本型、日期型），取最频繁的非缺失值填充；
    mean / median：仅适用于数值型字段。
    """
    _require_column(df, column)
    method_key = str(method).lower()
    if method_key not in FILL_METHODS:
        raise ValueError("填充方法必须为 mean、median 或 mode。")
    result = df.copy()

    if method_key == "mode":
        if classify_field(df[column]) == "numerical":
            values = to_numeric_series(df[column])
        else:
            values = df[column]
        blank = is_blank_series(values)
        present = values[~blank]
        modes = present.mode()
        if modes.empty:
            raise ValueError("该字段没有可用于众数填充的值。")
        result[column] = values.mask(blank, modes.iloc[0])
        return result

    _require_numerical(df, column)
    values = to_numeric_series(result[column])
    valid = values.dropna()
    if method_key == "mean":
        fill_value = valid.mean()
    else:
        fill_value = valid.median()
    if pd.isna(fill_value):
        raise ValueError("该字段没有有效数值，无法计算填充值。")
    result[column] = values.fillna(float(fill_value))
    return result


def fill_custom_value(df, column, custom_value):
    """使用用户指定的数值填充数值字段的缺失值。"""
    _require_numerical(df, column)
    try:
        value = float(str(custom_value).strip())
    except ValueError as exc:
        raise ValueError("自定义填充值必须为数值。") from exc
    if np.isnan(value):
        raise ValueError("自定义填充值必须为有效数值。")
    result = df.copy()
    result[column] = to_numeric_series(result[column]).fillna(value)
    return result


def delete_missing_records(df):
    """删除包含缺失值的记录。"""
    mask = _missing_record_mask(df)
    return df[~mask].reset_index(drop=True)


def missing_value_report(df) -> dict:
    """按记录维度统计缺失情况。"""
    total = int(len(df))
    missing = int(_missing_record_mask(df).sum())
    ratio = missing / total if total else 0.0
    return {"totalRecords": total, "missingRecordCount": missing, "missingRatio": ratio}


# ---------------------------------------------------------------- 行列转换

def row_to_column(df, key_column, value_column, delimiter=",", connector="",
                  prefix="", suffix=""):
    """行转列：按聚合键分组，将各组的值合并为一个单元格。

    每个值格式为 prefix + 值 + suffix，各项之间使用 delimiter + connector 连接。
    返回列为 [key_column, value_column] 的 DataFrame。
    """
    _require_column(df, key_column)
    _require_column(df, value_column)
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    work = df[[key_column, value_column]]
    work = work[~is_blank_series(work[key_column])]
    separator = delimiter + connector
    rows = []
    for key, group in work.groupby(key_column, sort=False):
        items = [f"{prefix}{value}{suffix}"
                 for value in group[value_column] if not is_blank_value(value)]
        rows.append({key_column: key, value_column: separator.join(items)})
    return pd.DataFrame(rows, columns=[key_column, value_column])


def _mark_value(value, mark: str) -> str:
    text = "" if is_blank_value(value) else str(value)
    if mark:
        return mark + text.replace(mark, mark * 2) + mark
    return text


def column_to_row(df, columns, connector="", prefix="", suffix="", text_marking="none"):
    """列转行：每条记录生成一行文本，值之间固定使用逗号分隔。"""
    if text_marking not in TEXT_MARKING_CHARS:
        raise ValueError("文本标记方式必须为 single、double 或 none。")
    mark = TEXT_MARKING_CHARS[text_marking]
    for column in columns:
        _require_column(df, column)
    separator = "," + connector
    lines = []
    for _, row in df[list(columns)].iterrows():
        items = [_mark_value(row[column], mark) for column in columns]
        lines.append(f"{prefix}{separator.join(items)}{suffix}")
    return pd.DataFrame({"row_text": lines})


# ---------------------------------------------------------------- 格式化

def parse_mapping_text(text: str) -> dict:
    """解析 原值=新值 形式的映射文本，多组之间使用 ; 或 , 分隔。"""
    pairs = {}
    for part in re.split(r"[;；,，]", text):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射格式错误：'{part}'，应为 原值=新值。")
        source, target = part.split("=", 1)
        source = source.strip()
        if not source:
            raise ValueError("映射的原值不能为空。")
        pairs[source] = target.strip()
    if not pairs:
        raise ValueError("未输入有效的映射关系。")
    return pairs


def apply_value_mapping(df, column, mapping: dict):
    """枚举值替换：按映射表替换字段值，未在映射表中的值保持不变。"""
    _require_column(df, column)
    result = df.copy()

    def _map(value):
        if is_blank_value(value):
            return value
        return mapping.get(str(value).strip(), value)

    result[column] = result[column].map(_map)
    return result


def format_numeric_column(df, column, decimal_places=None, percentage=False, scientific=False):
    """数值格式化：小数位数、百分比、科学计数法。"""
    _require_numerical(df, column)
    if decimal_places is not None and not (0 <= decimal_places <= 10):
        raise ValueError("小数位数必须在 0 到 10 之间。")
    result = df.copy()
    values = to_numeric_series(result[column])
    if percentage:
        values = values * 100

    def _format(value):
        if pd.isna(value):
            return np.nan
        if scientific:
            digits = decimal_places if decimal_places is not None else SCIENTIFIC_DEFAULT_DP
            return f"{value:.{digits}e}"
        if percentage:
            digits = decimal_places if decimal_places is not None else PERCENT_DEFAULT_DP
            return f"{value:.{digits}f}%"
        if decimal_places is not None:
            return f"{value:.{decimal_places}f}"
        return float(value)

    result[column] = values.map(_format)
    return result


def standardize_dates(df, column, date_format="date"):
    """日期标准化，仅输出 ISO 8601 格式（date 或 datetime）。"""
    _require_column(df, column)
    if date_format not in DATE_FORMATS:
        raise ValueError("日期格式必须为 date 或 datetime。")
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    if parsed.notna().sum() == 0:
        raise ValueError("字段中没有可识别的日期值。")
    formatted = parsed.dt.strftime(DATE_FORMATS[date_format])
    result[column] = formatted.where(parsed.notna(), result[column])
    return result


def process_string_column(df, column, mode):
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    _require_column(df, column)
    if mode not in STRING_FUNCS:
        raise ValueError("字符串处理模式无效。")
    func = STRING_FUNCS[mode]
    result = df.copy()
    result[column] = result[column].map(
        lambda value: value if is_blank_value(value) else func(str(value)))
    return result


def apply_formatting_rule(df, rule: FormattingRule):
    """按格式化规则处理整张表：映射、数值、日期、字符串。"""
    result = df.copy()
    for column in list(result.columns):
        mapping = rule.value_mappings.get(str(column))
        if mapping:
            result = apply_value_mapping(result, column, mapping)
        kind = classify_field(result[column])
        if kind == "numerical":
            if rule.decimal_places is not None or rule.percentage or rule.scientific_notation:
                result = format_numeric_column(result, column, rule.decimal_places,
                                               rule.percentage, rule.scientific_notation)
        elif kind == "date":
            if rule.date_format:
                result = standardize_dates(result, column, rule.date_format)
        elif kind == "text":
            if rule.string_mode:
                result = process_string_column(result, column, rule.string_mode)
    return result

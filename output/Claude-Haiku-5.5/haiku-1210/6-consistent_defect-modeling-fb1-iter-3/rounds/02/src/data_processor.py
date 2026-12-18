"""数据预处理模块。

包含：缺失值处理、异常值处理、Z-score 标准化、行列转换、
数据格式化（数值格式、日期标准化、字符串处理、枚举值替换）。
"""
from __future__ import annotations

import re
import warnings
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

NUMERIC_FILL_METHODS = ("mean", "median")
CATEGORY_FILL_METHODS = ("mode",)
CUSTOM_FILL_PREFIX = "custom:"
NUMBER_FORMATS = ("fixed", "percent", "scientific")
DATE_FORMATS = {
    "date": "%Y-%m-%d",
    "datetime": "%Y-%m-%dT%H:%M:%S",
}
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "remove_special")
TEXT_MARKING_MODES = ("none", "single", "double")
ROW_TO_COLUMN = "row_to_column"
COLUMN_TO_ROW = "column_to_row"
OUTLIER_ACTIONS = ("mark", "replace")
OUTLIER_MARK_SUFFIX = "_is_outlier"
ZSCORE_SUFFIX = "_zscore"


@dataclass
class Transformation:
    """行列转换配置。"""
    type: str
    aggregation_key: str = ""
    value_field: str = ""
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_marking_mode: str = "none"


@dataclass
class FormattingRule:
    """格式化规则。"""
    decimal_places: int = 2
    number_format: str = "fixed"
    date_format: str = "date"
    string_processing_mode: str = "none"


def check_column(df: pd.DataFrame, column: str) -> None:
    """检查字段是否存在。"""
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在。")


def is_numeric_series(series: pd.Series) -> bool:
    """判断是否为数值型序列（布尔型不视为数值）。"""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def infer_data_type(series: pd.Series) -> str:
    """推断字段类型：numerical / date / text。"""
    if is_numeric_series(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_bool_dtype(series):
        return "text"
    non_null = series.dropna()
    if non_null.empty:
        return "text"
    values = non_null.astype(str)
    numeric_ratio = pd.to_numeric(values, errors="coerce").notna().mean()
    if numeric_ratio >= 1.0:
        return "text"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(values, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "date"
    return "text"


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """对字段的缺失值进行填充，返回填充后的新 DataFrame。

    method 取值：
        "mean"           - 均值（仅数值字段）
        "median"         - 中位数（仅数值字段）
        "mode"           - 众数
        "custom:<值>"    - 自定义值（数值字段必须为数值）
    """
    check_column(df, column)
    series = df[column]
    method_raw = str(method).strip()
    method_text = method_raw.lower()
    numeric = is_numeric_series(series)

    if method_text in NUMERIC_FILL_METHODS:
        if not numeric:
            raise ValueError(f"字段 '{column}' 不是数值字段，{method_text} 填充仅适用于数值字段。")
        value = series.mean() if method_text == "mean" else series.median()
    elif method_text == "mode":
        modes = series.mode(dropna=True)
        value = modes.iloc[0] if not modes.empty else np.nan
    elif method_text.startswith(CUSTOM_FILL_PREFIX):
        raw = method_raw[len(CUSTOM_FILL_PREFIX):].strip()
        if numeric:
            try:
                value = float(raw)
            except ValueError:
                raise ValueError("自定义填充值必须为数值。")
        else:
            value = raw
    else:
        raise ValueError("不支持的填充方式，可选：mean（均值）、median（中位数）、mode（众数）、custom:<值>。")

    if not isinstance(value, str) and pd.isna(value):
        raise ValueError("该字段没有有效数值，无法计算填充值。")

    result = df.copy()
    result[column] = series.fillna(value)
    return result


def drop_missing_records(df: pd.DataFrame) -> pd.DataFrame:
    """删除包含缺失值的记录。"""
    return df.dropna().reset_index(drop=True)


# ---------------------------------------------------------------------------
# 异常值处理与 Z-score 标准化
# ---------------------------------------------------------------------------

def apply_outlier_action(df: pd.DataFrame, column: str,
                         outlier_mask: pd.Series, action: str) -> pd.DataFrame:
    """对异常值执行标记（mark）或替换（replace，替换为非异常值中位数）。"""
    check_column(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式必须为 mark（标记）或 replace（替换）。")
    mask = outlier_mask.reindex(df.index, fill_value=False).astype(bool)
    result = df.copy()
    if action == "mark":
        result[f"{column}{OUTLIER_MARK_SUFFIX}"] = mask
        return result

    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值字段，无法替换异常值。")
    normal_values = df[column][~mask].dropna()
    if normal_values.empty:
        raise ValueError("除异常值外没有有效数据，无法计算替换值。")
    replacement = float(normal_values.median())
    result[column] = df[column].astype(float).where(~mask, replacement)
    return result


def zscore_normalize(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """计算 Z-score 标准化结果，新增字段 <column>_zscore。"""
    check_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值字段，无法进行 Z-score 标准化。")
    series = df[column].astype(float)
    std = series.std(ddof=0)
    result = df.copy()
    if pd.isna(std) or std == 0:
        zscores = pd.Series(np.nan, index=df.index)
    else:
        zscores = (series - series.mean()) / std
    result[f"{column}{ZSCORE_SUFFIX}"] = zscores
    return result


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def _mark_text(text: str, mode: str) -> str:
    if mode == "single":
        return f"'{text}'"
    if mode == "double":
        return f'"{text}"'
    return text


def _join_items(items: List[str], delimiter: str, connector: str) -> str:
    """使用分隔符连接元素；若设置连接词，则在最后两个元素之间插入连接词。"""
    if not items:
        return ""
    if connector and len(items) >= 2:
        return f"{delimiter.join(items[:-1])}{connector}{items[-1]}"
    return delimiter.join(items)


def row_to_column(df: pd.DataFrame, transformation: Transformation) -> pd.DataFrame:
    """行转列：按聚合字段分组，将值字段的多行值合并为一个单元格。"""
    key = transformation.aggregation_key
    value = transformation.value_field
    check_column(df, key)
    check_column(df, value)
    if key == value:
        raise ValueError("聚合字段与值字段不能相同。")

    rows: List[Dict] = []
    for key_value, group in df.groupby(key, sort=False, dropna=False):
        items = [f"{transformation.prefix}{v}{transformation.suffix}"
                 for v in group[value].dropna().tolist()]
        rows.append({key: key_value,
                     value: _join_items(items, transformation.delimiter, transformation.connector)})
    return pd.DataFrame(rows, columns=[key, value])


def column_to_row(df: pd.DataFrame, transformation: Transformation) -> pd.DataFrame:
    """列转行（逐行模式）：将值字段中以逗号分隔的内容展开为多行，
    可选文本标记（单引号 / 双引号 / 不标记）。若指定聚合字段，则保留其值。"""
    value = transformation.value_field
    key = transformation.aggregation_key
    check_column(df, value)
    use_key = bool(key)
    if use_key:
        check_column(df, key)
        if key == value:
            raise ValueError("关联字段与值字段不能相同。")
    if transformation.text_marking_mode not in TEXT_MARKING_MODES:
        raise ValueError("文本标记方式无效。")

    key_values = df[key].tolist() if use_key else [None] * len(df)
    records: List[Dict] = []
    for raw, key_value in zip(df[value].tolist(), key_values):
        if pd.isna(raw):
            continue
        for part in str(raw).split(","):
            part = part.strip()
            if not part:
                continue
            item = (f"{transformation.prefix}"
                    f"{_mark_text(part, transformation.text_marking_mode)}"
                    f"{transformation.suffix}")
            record = {value: item}
            if use_key:
                record = {key: key_value, value: item}
            records.append(record)
    columns = [key, value] if use_key else [value]
    return pd.DataFrame(records, columns=columns)


def apply_transformation(df: pd.DataFrame, transformation: Transformation) -> pd.DataFrame:
    """根据配置执行行列转换。"""
    if transformation.type == ROW_TO_COLUMN:
        return row_to_column(df, transformation)
    if transformation.type == COLUMN_TO_ROW:
        return column_to_row(df, transformation)
    raise ValueError("未知的转换类型。")


# ---------------------------------------------------------------------------
# 枚举值替换
# ---------------------------------------------------------------------------

def parse_enum_mapping(text: str) -> Dict[str, str]:
    """解析用户输入的映射，格式：源值=目标值；多个映射用分号分隔。"""
    mapping: Dict[str, str] = {}
    for part in re.split(r"[;\n]", str(text)):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射格式错误：'{part}'，应为 源值=目标值。")
        source, target = part.split("=", 1)
        source = source.strip()
        if not source:
            raise ValueError("映射的源值不能为空。")
        mapping[source] = target.strip()
    if not mapping:
        raise ValueError("映射内容不能为空。")
    return mapping


def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """按映射替换字段中的枚举值。"""
    check_column(df, column)
    result = df.copy()
    result[column] = df[column].map(
        lambda v: v if pd.isna(v) else mapping.get(str(v), v)
    )
    return result


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def format_numeric_series(series: pd.Series, decimal_places: int, number_format: str) -> pd.Series:
    """数值格式化：固定小数、百分比或科学计数法。"""
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数值格式必须为 fixed、percent 或 scientific。")
    if not isinstance(decimal_places, int) or decimal_places < 0 or decimal_places > 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数。")
    values = series.astype(float)
    if number_format == "fixed":
        return values.round(decimal_places)
    if number_format == "percent":
        return values.map(
            lambda v: v if pd.isna(v) else f"{v * 100:.{decimal_places}f}%"
        )
    return values.map(
        lambda v: v if pd.isna(v) else f"{v:.{decimal_places}e}"
    )


def standardize_date_series(series: pd.Series, date_format: str) -> pd.Series:
    """日期标准化为 ISO 8601 格式。无法解析的值保持原样。"""
    if date_format not in DATE_FORMATS:
        raise ValueError("日期格式必须为 date（YYYY-MM-DD）或 datetime（YYYY-MM-DDTHH:MM:SS）。")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    formatted = parsed.dt.strftime(DATE_FORMATS[date_format])
    return formatted.where(parsed.notna(), series)


def parse_string_modes(mode_text: Optional[str]) -> List[str]:
    """解析字符串处理模式，多个模式使用 + 连接；none 或空表示不处理。"""
    if mode_text is None or str(mode_text).strip() in ("", "none"):
        return []
    modes = [m.strip().lower() for m in str(mode_text).split("+") if m.strip()]
    for mode in modes:
        if mode not in STRING_MODES:
            raise ValueError(f"不支持的字符串处理模式：{mode}")
    return modes


def process_string_series(series: pd.Series, mode_text: Optional[str]) -> pd.Series:
    """字符串处理：大小写转换、空格去除、特殊字符过滤。"""
    modes = parse_string_modes(mode_text)
    funcs = {
        "upper": str.upper,
        "lower": str.lower,
        "title": str.title,
        "trim": str.strip,
        "remove_spaces": lambda s: re.sub(r"\s+", "", s),
        "remove_special": lambda s: re.sub(r"[^\w\s]", "", s),
    }
    result = series.map(lambda v: v if pd.isna(v) else str(v))
    for mode in modes:
        func = funcs[mode]
        result = result.map(lambda v, f=func: v if pd.isna(v) else f(v))
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """按格式化规则处理所有字段：数值字段格式化、日期字段标准化、文本字段字符串处理。"""
    result = df.copy()
    for column in df.columns:
        series = df[column]
        data_type = infer_data_type(series)
        if data_type == "numerical":
            result[column] = format_numeric_series(series, rule.decimal_places, rule.number_format)
        elif data_type == "date":
            result[column] = standardize_date_series(series, rule.date_format)
        elif parse_string_modes(rule.string_processing_mode):
            result[column] = process_string_series(series, rule.string_processing_mode)
    return result

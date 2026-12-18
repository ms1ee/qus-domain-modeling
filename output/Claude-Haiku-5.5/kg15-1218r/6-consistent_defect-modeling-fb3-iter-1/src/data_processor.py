"""数据格式转换、数据格式化、缺失值处理与异常值处理模块。"""
import re
import warnings
from collections import Counter
from dataclasses import dataclass

import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

from src.analysis import (
    compute_iqr_bounds,
    mark_outliers_iqr,
    zscore_outlier_mask,
    zscore_series,
)

DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "remove_spaces", "filter_special")
MARKING_MODES = ("none", "single", "double")


@dataclass
class TransformationConfig:
    """行列转换配置。

    delimiter: 行转列时各项之间的分隔符（列转行固定为逗号）。
    connector: 中间连接符，插入在分隔符之后、每一项之前（与分隔符组合使用）。
    prefix_text / suffix_text: 每一项的前缀与后缀文本。
    text_marking_mode: 列转行时的文本标记方式（none / single / double）。
    aggregation_key: 行转列时的聚合关键字字段。
    """
    delimiter: str = ","
    connector: str = ""
    prefix_text: str = ""
    suffix_text: str = ""
    text_marking_mode: str = "none"
    aggregation_key: str | None = None


@dataclass
class FormattingRule:
    decimal_places: int = 2
    number_format: str = "decimal"
    date_format: str = "date"
    string_processing_mode: str | None = None


def _require_columns(df: pd.DataFrame, names) -> None:
    for name in names:
        if name not in df.columns:
            raise KeyError(f"字段不存在：{name}")


def _require_numeric(df: pd.DataFrame, column: str) -> None:
    _require_columns(df, [column])
    series = df[column]
    if not is_numeric_dtype(series) or is_bool_dtype(series):
        raise ValueError(f"字段 '{column}' 不是数值字段，无法执行该操作。")


def _coerce_numeric_column(df: pd.DataFrame, column: str) -> pd.Series:
    """返回数值化的字段序列：数值字段直接返回；全部非空值均可转换的对象字段也视为数值字段。"""
    _require_columns(df, [column])
    series = df[column]
    if is_bool_dtype(series):
        raise ValueError(f"字段 '{column}' 不是数值字段，无法执行该操作。")
    if is_numeric_dtype(series):
        return series
    non_null = series.dropna()
    converted = pd.to_numeric(non_null, errors="coerce")
    if non_null.empty or converted.notna().all():
        result = pd.to_numeric(series, errors="coerce")
        return result
    raise ValueError(f"字段 '{column}' 不是数值字段，无法执行该操作。")


def _apply_valid(series: pd.Series, func) -> pd.Series:
    return series.map(lambda value: value if pd.isna(value) else func(value))


def _mark(value, mode: str) -> str:
    text = str(value)
    if mode == "single":
        return f"'{text}'"
    if mode == "double":
        return f'"{text}"'
    return text


def _wrap_item(value, config: TransformationConfig) -> str:
    return f"{config.prefix_text}{value}{config.suffix_text}"


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def row_to_column(df: pd.DataFrame, value_column: str, config: TransformationConfig) -> pd.DataFrame:
    """行转列：按聚合关键字分组，将同组的取值合并为一个单元格。"""
    key = config.aggregation_key
    if not key:
        raise ValueError("请指定聚合关键字字段。")
    _require_columns(df, [key, value_column])
    if key == value_column:
        raise ValueError("聚合关键字与合并字段不能相同。")
    result_column = f"{value_column}_合并"
    separator = config.delimiter + config.connector
    subset = df[[key, value_column]].dropna(subset=[key, value_column])
    rows = []
    for key_value, group in subset.groupby(key, sort=False):
        items = [_wrap_item(value, config) for value in group[value_column]]
        rows.append({key: key_value, result_column: separator.join(items)})
    return pd.DataFrame(rows, columns=[key, result_column])


def column_to_row(df: pd.DataFrame, columns, config: TransformationConfig) -> pd.DataFrame:
    """列转行（逐行模式）：每行的所选字段合并为一个文本，固定使用逗号分隔。"""
    columns = list(columns)
    _require_columns(df, columns)
    if not columns:
        raise ValueError("请至少选择一个字段。")
    if config.text_marking_mode not in MARKING_MODES:
        raise ValueError("不支持的文本标记方式。")
    separator = "," + config.connector
    rows = []
    for _, row in df[columns].iterrows():
        items = [
            _wrap_item(_mark(value, config.text_marking_mode), config)
            for value in row.tolist() if not pd.isna(value)
        ]
        rows.append(separator.join(items))
    return pd.DataFrame({"记录序号": range(1, len(rows) + 1), "合并结果": rows})


# ---------------------------------------------------------------------------
# 枚举替换
# ---------------------------------------------------------------------------

def parse_mapping_text(text: str) -> dict:
    """解析 原值=新值 形式的映射文本，多组之间用分号或逗号分隔。"""
    entries = [entry.strip() for entry in re.split(r"[;,；，]", text) if entry.strip()]
    if not entries:
        raise ValueError("映射规则不能为空，格式为 原值=新值。")
    mapping = {}
    for entry in entries:
        if "=" not in entry:
            raise ValueError(f"映射规则格式错误：'{entry}'，应为 原值=新值。")
        key, value = entry.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"映射规则格式错误：'{entry}'，原值不能为空。")
        mapping[key] = value.strip()
    return mapping


def apply_mapping(df: pd.DataFrame, column: str, mapping: dict) -> pd.DataFrame:
    _require_columns(df, [column])
    string_map = {str(key): value for key, value in mapping.items()}
    result = df.copy()
    result[column] = result[column].map(
        lambda value: value if pd.isna(value) else string_map.get(str(value), value)
    )
    return result


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def format_numeric(df: pd.DataFrame, columns, decimal_places: int, number_format: str) -> pd.DataFrame:
    if number_format not in NUMBER_FORMATS:
        raise ValueError("不支持的数值格式。")
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数。")
    result = df.copy()
    for column in columns:
        _require_numeric(result, column)
        series = pd.to_numeric(result[column], errors="coerce")
        if number_format == "decimal":
            result[column] = series.round(decimal_places)
        elif number_format == "percent":
            result[column] = _apply_valid(series, lambda v: f"{v * 100:.{decimal_places}f}%")
        else:
            result[column] = _apply_valid(series, lambda v: f"{v:.{decimal_places}e}")
    return result


def standardize_dates(df: pd.DataFrame, columns, date_format: str = "date") -> pd.DataFrame:
    """将日期字段统一为 ISO 8601 格式。无法解析的值将变为空值。"""
    if date_format not in DATE_FORMATS:
        raise ValueError("不支持的日期格式，仅支持 ISO 8601 格式。")
    result = df.copy()
    for column in columns:
        _require_columns(result, [column])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(result[column], errors="coerce")
        result[column] = parsed.dt.strftime(DATE_FORMATS[date_format])
    return result


def _transform_text(text: str, mode: str) -> str:
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", text)
    if mode == "filter_special":
        return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", text)
    raise ValueError("不支持的字符串处理方式。")


def process_strings(df: pd.DataFrame, columns, mode: str) -> pd.DataFrame:
    if mode not in STRING_MODES:
        raise ValueError("不支持的字符串处理方式。")
    result = df.copy()
    for column in columns:
        _require_columns(result, [column])
        result[column] = _apply_valid(result[column], lambda v: _transform_text(str(v), mode))
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule, numeric_columns,
                          date_columns, text_columns) -> pd.DataFrame:
    """按格式规则依次执行数值格式化、日期标准化与字符串处理。"""
    result = df.copy()
    if numeric_columns:
        result = format_numeric(result, numeric_columns, rule.decimal_places, rule.number_format)
    if date_columns:
        result = standardize_dates(result, date_columns, rule.date_format)
    if text_columns and rule.string_processing_mode:
        result = process_strings(result, text_columns, rule.string_processing_mode)
    return result


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def missing_value_statistics(df: pd.DataFrame) -> dict:
    """按记录维度统计缺失值情况。"""
    total = len(df)
    with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    ratio = with_missing / total if total else 0.0
    return {"total": total, "with_missing": with_missing, "ratio": ratio}


def delete_missing_records(df: pd.DataFrame, columns=None) -> pd.DataFrame:
    if columns:
        return df.dropna(subset=list(columns)).copy()
    return df.dropna().copy()


def _mode_value(series: pd.Series):
    """计算众数：出现次数最多者；次数相同时取最先出现的值。适用于任意类型字段。"""
    values = series.dropna().tolist()
    if not values:
        return None
    # Counter.most_common 对同频次元素保持首次出现顺序
    return Counter(values).most_common(1)[0][0]


def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """缺失值填充。

    method 取值：
      'mode'           众数填充（适用于任意字段）；
      'mean' / 'median' / 'custom:<数值>'  仅适用于数值字段。
    """
    _require_columns(df, [column])
    text = str(method).strip()
    lowered = text.lower()

    if lowered == "mode":
        series = df[column]
        fill_value = _mode_value(series)
        if fill_value is None:
            raise ValueError("该字段没有有效值，无法计算众数。")
        result = df.copy()
        result[column] = series.fillna(fill_value)
        return result

    series = _coerce_numeric_column(df, column)
    if lowered == "mean":
        fill_value = series.mean()
    elif lowered == "median":
        fill_value = series.median()
    elif lowered.startswith("custom:"):
        raw_value = text[len("custom:"):].strip()
        try:
            fill_value = float(raw_value)
        except ValueError as exc:
            raise ValueError("自定义填充值必须为数值。") from exc
    else:
        raise ValueError("不支持的填充方式，可选：mean、median、mode、custom:<数值>。")
    if pd.isna(fill_value):
        raise ValueError("该字段没有有效值，无法计算填充值。")
    result = df.copy()
    result[column] = series.fillna(fill_value)
    return result


# ---------------------------------------------------------------------------
# 异常值处理与 Z-score 标准化
# ---------------------------------------------------------------------------

def _zscore_bounds(df: pd.DataFrame, column: str, threshold: float) -> tuple[float, float]:
    series = pd.to_numeric(df[column], errors="coerce")
    mean = float(series.mean())
    std = float(series.std(ddof=1))
    return mean - threshold * std, mean + threshold * std


def handle_outliers(df: pd.DataFrame, column: str, method: str, handling_mode: str,
                    z_threshold: float = 3.0) -> pd.DataFrame:
    """异常值处理。method: iqr / zscore；handling_mode: mark（标记）/ replace（替换为边界值）。"""
    _require_numeric(df, column)
    if method == "iqr":
        mask = mark_outliers_iqr(df, column)
        bounds = compute_iqr_bounds(df, column)
        lower, upper = bounds["lower"], bounds["upper"]
    elif method == "zscore":
        mask = zscore_outlier_mask(df, column, z_threshold)
        lower, upper = _zscore_bounds(df, column, z_threshold)
    else:
        raise ValueError("不支持的异常检测方法。")

    result = df.copy()
    if handling_mode == "mark":
        result[f"{column}_是否异常"] = mask.astype(bool)
    elif handling_mode == "replace":
        values = pd.to_numeric(result[column], errors="coerce").astype(float)
        result[column] = values.where(~mask, values.clip(lower, upper))
    else:
        raise ValueError("不支持的处理方式，可选：mark、replace。")
    return result


def zscore_normalize(df: pd.DataFrame, column: str, threshold: float) -> pd.DataFrame:
    """Z-score 标准化：新增标准化列及按阈值判定的异常标记列。"""
    _require_numeric(df, column)
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score 阈值必须为正数。")
    result = df.copy()
    result[f"{column}_Z分数"] = zscore_series(df, column)
    result[f"{column}_Z异常"] = zscore_outlier_mask(df, column, threshold)
    return result

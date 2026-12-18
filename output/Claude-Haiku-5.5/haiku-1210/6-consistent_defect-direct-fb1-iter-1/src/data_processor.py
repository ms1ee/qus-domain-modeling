"""数据格式操作、缺失值处理与异常值处理模块。"""
from __future__ import annotations

import re
import warnings
from dataclasses import dataclass
from typing import Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
NUMERIC_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "remove_spaces", "filter_special")
QUOTE_MODES = ("none", "single", "double")
OUTLIER_ACTIONS = ("mark", "replace")
FILL_METHODS = ("mean", "median", "mode")
_QUOTE_CHARS = {"none": ("", ""), "single": ("'", "'"), "double": ('"', '"')}
_COMMA = ","


@dataclass
class TransformConfig:
    """行列转换配置。

    delimiter: 行转列时的值分隔符（列转行固定为逗号）
    connector: 中间连接符（行转列：键与合并结果之间；列转行：字段名与值之间）
    prefix / suffix: 每个值前后附加的文本
    quote_mode: 列转行的文本标记方式（none / single / double）
    """
    delimiter: str = _COMMA
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    quote_mode: str = "none"


def _iqr_bounds(series: pd.Series) -> Tuple[float, float]:
    """计算 IQR 下界与上界（与 analysis.iqr_bounds 相同的规则，本模块自包含）。"""
    values = series.dropna().astype(float)
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def _ensure_column(df: pd.DataFrame, column) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _is_numeric(series: pd.Series) -> bool:
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def _require_numeric(df: pd.DataFrame, column) -> None:
    _ensure_column(df, column)
    if not _is_numeric(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段。")


def _is_missing(value) -> bool:
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _to_text(value) -> str:
    if _is_missing(value):
        return ""
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value)


def _mark_text(text: str, mode: str) -> str:
    if mode not in _QUOTE_CHARS:
        raise ValueError("文本标记方式仅支持 none、single、double。")
    left, right = _QUOTE_CHARS[mode]
    if mode == "single":
        text = text.replace("'", "''")
    elif mode == "double":
        text = text.replace('"', '""')
    return f"{left}{text}{right}"


def row_to_column(df: pd.DataFrame, key_column, value_column,
                  config: TransformConfig) -> pd.DataFrame:
    """行转列：按聚合键分组，将同一键下的值用分隔符合并为一个单元格。"""
    _ensure_column(df, key_column)
    _ensure_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    work = df[[key_column, value_column]].dropna(subset=[key_column])
    records = []
    for key, group in work.groupby(key_column, sort=False):
        items = [config.prefix + _to_text(v) + config.suffix
                 for v in group[value_column] if not _is_missing(v)]
        aggregated = config.delimiter.join(items)
        row = {key_column: key, value_column: aggregated}
        if config.connector:
            row["合并结果"] = f"{_to_text(key)}{config.connector}{aggregated}"
        records.append(row)
    columns = [key_column, value_column] + (["合并结果"] if config.connector else [])
    return pd.DataFrame(records, columns=columns)


def column_to_row(df: pd.DataFrame, columns: Sequence, config: TransformConfig) -> pd.DataFrame:
    """列转行（逐行模式）：每一行的所选字段值按逗号拼接为一个字符串。"""
    if not columns:
        raise ValueError("请至少选择一个字段。")
    for col in columns:
        _ensure_column(df, col)
    lines = []
    for _, row in df[list(columns)].iterrows():
        parts = []
        for col in columns:
            text = _mark_text(config.prefix + _to_text(row[col]) + config.suffix,
                              config.quote_mode)
            if config.connector:
                text = f"{col}{config.connector}{text}"
            parts.append(text)
        lines.append(_COMMA.join(parts))
    return pd.DataFrame({"行合并结果": lines})


def _candidate_keys(value) -> list:
    keys = [str(value).strip()]
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        keys.append(str(int(value)))
    return keys


def replace_enum_values(df: pd.DataFrame, column, mapping: dict) -> pd.DataFrame:
    """枚举值替换：按交互输入的 键=值 映射替换字段取值，未匹配的值保持不变。"""
    _ensure_column(df, column)
    if not mapping:
        raise ValueError("映射关系不能为空。")
    result = df.copy()

    def _replace(value):
        if _is_missing(value):
            return value
        for key in _candidate_keys(value):
            if key in mapping:
                return mapping[key]
        return value

    result[column] = result[column].map(_replace)
    return result


def format_numeric(df: pd.DataFrame, column, mode: str = "decimal",
                   decimals: int = 2) -> pd.DataFrame:
    """数值格式化：保留小数位、百分比或科学计数法。"""
    _require_numeric(df, column)
    if mode not in NUMERIC_MODES:
        raise ValueError("数值格式化方式仅支持 decimal、percent、scientific。")
    if decimals < 0:
        raise ValueError("小数位数不能为负数。")
    result = df.copy()
    series = result[column]
    if mode == "decimal":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = series.map(
            lambda v: v if _is_missing(v) else f"{v * 100:.{decimals}f}%")
    else:
        result[column] = series.map(
            lambda v: v if _is_missing(v) else f"{v:.{decimals}e}")
    return result


def standardize_dates(df: pd.DataFrame, column, fmt: str = "date") -> pd.DataFrame:
    """日期标准化：统一为 ISO 8601 格式（YYYY-MM-DD 或 YYYY-MM-DDTHH:MM:SS）。无法解析的值保持原样。"""
    _ensure_column(df, column)
    if fmt not in DATE_FORMATS:
        raise ValueError("日期格式仅支持 date 或 datetime（ISO 8601）。")
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    output = []
    for original, ts in zip(result[column], parsed):
        if pd.isna(ts):
            output.append(original)
        else:
            output.append(ts.strftime(DATE_FORMATS[fmt]))
    result[column] = output
    return result


def _remove_spaces(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _filter_special(text: str) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff\s]", "", text)


_STRING_FUNCS = {
    "upper": str.upper,
    "lower": str.lower,
    "title": str.title,
    "remove_spaces": _remove_spaces,
    "filter_special": _filter_special,
}


def process_strings(df: pd.DataFrame, column, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    _ensure_column(df, column)
    if mode not in _STRING_FUNCS:
        raise ValueError("字符串处理方式不受支持。")
    func = _STRING_FUNCS[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: func(v) if isinstance(v, str) else v)
    return result


def _parse_fill_value(method) -> Optional[float]:
    """若 method 表示自定义数值（"custom:<数值>" 或裸数值），返回该数值；否则返回 None。"""
    if isinstance(method, (int, float, np.integer, np.floating)) and not isinstance(method, bool):
        return float(method)
    text = str(method).strip()
    if text.lower().startswith("custom:"):
        text = text.split(":", 1)[1].strip()
        try:
            return float(text)
        except ValueError as exc:
            raise ValueError("自定义填充值必须为数字。") from exc
    try:
        return float(text)
    except ValueError:
        return None


def handle_missing_values_fill(df: pd.DataFrame, column, method: str) -> pd.DataFrame:
    """填充数值字段的缺失值。

    method 取值：
    - "mean"：均值
    - "median"：中位数
    - "mode"：众数
    - "custom:<数值>" 或 直接传入数值（如 "0"、"99.5"）：自定义值
    """
    _require_numeric(df, column)
    result = df.copy()
    series = result[column]
    text = str(method).strip().lower()
    custom = _parse_fill_value(method) if text not in FILL_METHODS else None
    if text == "mean":
        value = series.mean()
    elif text == "median":
        value = series.median()
    elif text == "mode":
        modes = series.dropna().mode()
        value = modes.iloc[0] if not modes.empty else np.nan
    elif custom is not None:
        value = custom
    else:
        raise ValueError("不支持的填充方法，可选：mean、median、mode 或 custom:<数值>。")
    if _is_missing(value):
        raise ValueError("无法计算填充值：该字段没有有效数值。")
    result[column] = series.fillna(value)
    return result


def missing_statistics(df: pd.DataFrame) -> dict:
    """按记录维度统计缺失情况（不按字段统计）。"""
    total = len(df)
    missing_mask = df.isna().any(axis=1)
    missing_records = int(missing_mask.sum())
    return {
        "total_records": total,
        "missing_records": missing_records,
        "complete_records": total - missing_records,
        "missing_record_ratio": (missing_records / total) if total else 0.0,
    }


def drop_missing_rows(df: pd.DataFrame, columns: Optional[Sequence] = None) -> pd.DataFrame:
    """删除缺失值记录。columns 为空时检查所有字段，否则仅检查指定字段。"""
    if columns:
        for col in columns:
            _ensure_column(df, col)
        result = df.dropna(subset=list(columns))
    else:
        result = df.dropna()
    return result.reset_index(drop=True)


def zscore_normalize(df: pd.DataFrame, column, threshold: float) -> pd.DataFrame:
    """Z-score 标准化：新增标准化字段与异常标记字段（|z| > threshold）。"""
    _require_numeric(df, column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    result = df.copy()
    values = result[column].astype(float)
    mean = values.mean()
    std = values.std(ddof=0)
    if pd.isna(std) or std == 0:
        z = pd.Series(np.where(values.isna(), np.nan, 0.0), index=values.index)
    else:
        z = (values - mean) / std
    result[f"{column}_zscore"] = z
    result[f"{column}_is_outlier"] = z.abs() > threshold
    return result


def handle_outliers(df: pd.DataFrame, column, action: str) -> pd.DataFrame:
    """基于 IQR 的异常值处理。

    action:
    - "mark"：新增 {column}_is_outlier 标记字段
    - "replace"：使用非异常值的中位数替换异常值
    """
    _require_numeric(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式仅支持 mark 或 replace。")
    result = df.copy()
    series = result[column]
    lower, upper = _iqr_bounds(series)
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    if action == "mark":
        result[f"{column}_is_outlier"] = mask
    else:
        normal = series[(~mask) & series.notna()]
        if normal.empty:
            raise ValueError("无法替换异常值：没有正常值可用于计算中位数。")
        result[column] = series.where(~mask, normal.median())
    return result


def apply_rule(df: pd.DataFrame, rule: dict) -> pd.DataFrame:
    """执行单条格式化规则。rule 为字典，type 取 enum / numeric / date / string。"""
    kind = rule.get("type")
    column = rule.get("column")
    if kind == "enum":
        return replace_enum_values(df, column, rule["mapping"])
    if kind == "numeric":
        return format_numeric(df, column, rule.get("mode", "decimal"), rule.get("decimals", 2))
    if kind == "date":
        return standardize_dates(df, column, rule.get("fmt", "date"))
    if kind == "string":
        return process_strings(df, column, rule["mode"])
    raise ValueError(f"未知的格式化规则类型：{kind}")


def apply_format_rules(df: pd.DataFrame, rules: Sequence[dict]) -> pd.DataFrame:
    """按顺序应用一组格式化规则。"""
    result = df
    for rule in rules:
        result = apply_rule(result, rule)
    return result

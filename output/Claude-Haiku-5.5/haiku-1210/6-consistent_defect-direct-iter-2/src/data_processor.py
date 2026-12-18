"""数据格式操作与缺失值处理模块。"""
from __future__ import annotations

import re
import warnings
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

CUSTOM_FILL_PREFIX = "custom:"
FILL_METHODS = ("mean", "median", "mode")
NUMBER_FORMAT_MODES = ("decimal", "percent", "scientific")
DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "remove_special")
QUOTE_MARKS = {"single": "'", "double": '"', "none": ""}
ROW_TEXT_COLUMN = "row_text"


def _to_text(value) -> str:
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value)


def _require_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _is_numeric(series: pd.Series) -> bool:
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def _require_numeric(df: pd.DataFrame, column: str) -> None:
    _require_column(df, column)
    if not _is_numeric(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """对数值字段的缺失值进行填充。

    method 取值：'mean'（均值）、'median'（中位数）、'mode'（众数），
    或 'custom:<数值>'（自定义数值）。返回填充后的新 DataFrame。
    """
    _require_numeric(df, column)
    result = df.copy()
    series = result[column]
    if method.startswith(CUSTOM_FILL_PREFIX):
        raw = method[len(CUSTOM_FILL_PREFIX):].strip()
        try:
            fill_value = float(raw)
        except ValueError as exc:
            raise ValueError("自定义填充值必须为数值。") from exc
    elif method == "mean":
        fill_value = series.mean()
    elif method == "median":
        fill_value = series.median()
    elif method == "mode":
        modes = series.mode()
        if modes.empty:
            raise ValueError(f"字段 '{column}' 没有有效的众数。")
        fill_value = modes.iloc[0]
    else:
        raise ValueError(f"不支持的填充方式：{method}")
    if pd.isna(fill_value):
        raise ValueError(f"字段 '{column}' 没有有效数据，无法计算填充值。")
    result[column] = series.fillna(fill_value)
    return result


def delete_missing_rows(df: pd.DataFrame, columns: Optional[Sequence[str]] = None) -> pd.DataFrame:
    """删除含缺失值的记录；columns 为空时依据所有字段判断。"""
    subset = None
    if columns:
        for column in columns:
            _require_column(df, column)
        subset = list(columns)
    return df.dropna(subset=subset).reset_index(drop=True)


def missing_record_stats(df: pd.DataFrame) -> Dict[str, float]:
    """按记录维度统计缺失情况。"""
    total = int(len(df))
    missing = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "total_records": total,
        "missing_records": missing,
        "complete_records": total - missing,
        "missing_ratio": (missing / total) if total else 0.0,
    }


def parse_mapping_text(text: str) -> Dict[str, str]:
    """解析 原值=新值 形式的映射文本，多组之间以逗号、分号分隔。"""
    mapping: Dict[str, str] = {}
    for part in re.split(r"[,，;；]", text):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射格式错误：'{part}'，应为 原值=新值。")
        key, value = part.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError("映射的原值不能为空。")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("映射关系不能为空。")
    return mapping


def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """枚举值替换：依据 mapping（原值字符串 -> 新值）替换字段取值。"""
    _require_column(df, column)
    if not mapping:
        raise ValueError("映射关系不能为空。")
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else mapping.get(_to_text(v), v)
    )
    return result


def format_numeric(df: pd.DataFrame, columns: Sequence[str], mode: str = "decimal",
                   decimal_places: int = 2) -> pd.DataFrame:
    """数值格式化：小数位保留、百分比、科学计数法。"""
    if mode not in NUMBER_FORMAT_MODES:
        raise ValueError("不支持的数值格式模式。")
    if not isinstance(decimal_places, int) or decimal_places < 0:
        raise ValueError("小数位数必须为非负整数。")
    result = df.copy()
    for column in columns:
        _require_numeric(result, column)
        values = result[column].astype(float)
        if mode == "decimal":
            result[column] = values.round(decimal_places)
        elif mode == "percent":
            result[column] = values.map(
                lambda v: None if pd.isna(v) else f"{v * 100:.{decimal_places}f}%"
            )
        else:
            result[column] = values.map(
                lambda v: None if pd.isna(v) else f"{v:.{decimal_places}e}"
            )
    return result


def standardize_dates(df: pd.DataFrame, columns: Sequence[str], fmt: str = "date") -> pd.DataFrame:
    """日期标准化，统一输出 ISO 8601 格式。"""
    if fmt not in DATE_FORMATS:
        raise ValueError("不支持的日期格式。")
    result = df.copy()
    for column in columns:
        _require_column(result, column)
        original = result[column]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(original, errors="coerce")
        invalid = parsed.isna() & original.notna()
        if invalid.any():
            raise ValueError(f"字段 '{column}' 中有 {int(invalid.sum())} 个值无法识别为日期。")
        formatted = parsed.dt.strftime(DATE_FORMATS[fmt])
        result[column] = formatted.where(parsed.notna(), None)
    return result


_STRING_TRANSFORMS = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "title": lambda s: s.title(),
    "strip": lambda s: s.strip(),
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "remove_special": lambda s: re.sub(r"[^\w\s]", "", s),
}


def process_strings(df: pd.DataFrame, columns: Sequence[str], mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、空格去除、特殊字符过滤。"""
    if mode not in STRING_MODES:
        raise ValueError("不支持的字符串处理模式。")
    func = _STRING_TRANSFORMS[mode]
    result = df.copy()
    for column in columns:
        _require_column(result, column)
        series = result[column]
        if _is_numeric(series) or ptypes.is_datetime64_any_dtype(series):
            raise ValueError(f"字段 '{column}' 不是文本字段，无法进行字符串处理。")
        result[column] = series.map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


def row_to_column(df: pd.DataFrame, key_column: str, value_columns: Sequence[str],
                  delimiter: str = ",", connector: str = "", prefix: str = "",
                  suffix: str = "") -> pd.DataFrame:
    """行转列（聚合）：按关键字段分组，将各值字段的多行取值合并为一行。

    每个取值形式为 前缀+值+后缀；取值之间以 分隔符+连接符 连接。
    """
    _require_column(df, key_column)
    values = list(value_columns)
    if not values:
        raise ValueError("请至少选择一个值字段。")
    for column in values:
        _require_column(df, column)
        if column == key_column:
            raise ValueError("值字段不能与聚合关键字段相同。")
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    joiner = delimiter + connector
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        row = {key_column: key}
        for column in values:
            items = [f"{prefix}{_to_text(v)}{suffix}" for v in group[column] if pd.notna(v)]
            row[column] = joiner.join(items)
        rows.append(row)
    return pd.DataFrame(rows, columns=[key_column] + values)


def column_to_row(df: pd.DataFrame, columns: Sequence[str], connector: str = "",
                  prefix: str = "", suffix: str = "", quote: str = "none") -> pd.DataFrame:
    """列转行（逐行模式）：每条记录生成一行文本，字段值之间固定使用英文逗号分隔。

    connector 不为空时，输出形式为 字段名+连接符+值；quote 为文本标记方式
    （single 单引号 / double 双引号 / none 不加标记），仅作用于文本值。
    """
    cols = list(columns)
    if not cols:
        raise ValueError("请至少选择一个字段。")
    for column in cols:
        _require_column(df, column)
    if quote not in QUOTE_MARKS:
        raise ValueError("不支持的文本标记方式。")
    mark = QUOTE_MARKS[quote]
    texts = []
    for record in df[cols].itertuples(index=False, name=None):
        parts = []
        for column, value in zip(cols, record):
            if pd.isna(value):
                text = ""
            else:
                text = f"{prefix}{_to_text(value)}{suffix}"
                if mark and isinstance(value, str):
                    text = f"{mark}{text}{mark}"
            parts.append(f"{column}{connector}{text}" if connector else text)
        texts.append(",".join(parts))
    return pd.DataFrame({ROW_TEXT_COLUMN: texts})


def apply_format_rules(df: pd.DataFrame, rules: Optional[dict]) -> pd.DataFrame:
    """按已配置的格式化规则处理数据（用于导出时应用格式化规则）。

    rules 结构：
      enum:   [{"column": str, "mapping": {原值: 新值}}, ...]
      number: {"columns": [...], "mode": str, "decimal_places": int}
      date:   {"columns": [...], "fmt": str}
      string: {"columns": [...], "mode": str}
    """
    result = df.copy()
    if not rules:
        return result
    for item in rules.get("enum", []):
        column = item.get("column")
        if column in result.columns and item.get("mapping"):
            result = replace_enum_values(result, column, item["mapping"])
    number = rules.get("number")
    if number:
        columns = [c for c in number.get("columns", [])
                   if c in result.columns and _is_numeric(result[c])]
        if columns:
            result = format_numeric(result, columns, number.get("mode", "decimal"),
                                    int(number.get("decimal_places", 2)))
    date = rules.get("date")
    if date:
        columns = [c for c in date.get("columns", []) if c in result.columns]
        if columns:
            result = standardize_dates(result, columns, date.get("fmt", "date"))
    string = rules.get("string")
    if string:
        columns = [c for c in string.get("columns", [])
                   if c in result.columns and not _is_numeric(result[c])]
        if columns:
            result = process_strings(result, columns, string.get("mode", "strip"))
    return result

"""数据预处理模块：缺失值处理、异常值处理、行列转换、枚举映射与数据格式化等。"""

import os
import re
import warnings
from datetime import datetime

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

from analysis import (
    get_outlier_bounds,
    is_numeric_column,
    outlier_mask,
    require_column,
    require_numeric_column,
)
from excel_io import infer_field_type
from models import FormattingRule, TransformationConfig

OUTLIER_HANDLING_MODES = ("mark", "clip", "missing", "remove")
TEXT_MARK_MODES = ("none", "single", "double")
STRING_PROCESSING_MODES = ("upper", "lower", "title", "remove_spaces", "remove_special")
NUMBER_FORMATS = ("fixed", "percent", "scientific")

DELIMITER_OPTIONS = {"auto": None, "comma": ",", "semicolon": ";", "space": " ", "tab": "\t"}
DELIMITER_PRIORITY = [",", ";", "\t", " "]


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def missing_value_summary(df) -> dict:
    """按字段与记录维度统计缺失值。"""
    total_rows = len(df)
    field_rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        field_rows.append({
            "字段": str(col),
            "缺失数量": missing,
            "缺失比例": (missing / total_rows) if total_rows else 0.0,
        })
    missing_records = int(df.isna().any(axis=1).sum()) if total_rows else 0
    return {
        "fields": pd.DataFrame(field_rows),
        "total_rows": total_rows,
        "missing_records": missing_records,
        "missing_record_ratio": (missing_records / total_rows) if total_rows else 0.0,
        "total_missing_cells": int(df.isna().sum().sum()),
    }


def delete_missing_values(df, column=None) -> pd.DataFrame:
    """删除缺失值记录。指定字段时仅删除该字段缺失的记录，否则删除任一字段缺失的记录。"""
    if column is not None:
        require_column(df, column)
        return df.dropna(subset=[column]).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


def _coerce_custom_value(series, raw):
    if raw == "":
        raise ValueError("自定义填充值不能为空。")
    if is_numeric_column(series):
        try:
            return float(raw)
        except ValueError as exc:
            raise ValueError("数值字段的自定义填充值必须为数字。") from exc
    return raw


def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """填充缺失值。

    method 取值：
      - "mean"：均值（仅数值字段）
      - "median"：中位数（仅数值字段）
      - "mode"：众数
      - "custom:<值>"：自定义值
    返回填充后的新 DataFrame。
    """
    require_column(df, column)
    result = df.copy()
    series = result[column]
    method_text = str(method).strip()
    lowered = method_text.lower()

    if lowered == "mean":
        require_numeric_column(df, column)
        value = series.mean()
    elif lowered == "median":
        require_numeric_column(df, column)
        value = series.median()
    elif lowered == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError(f"字段 '{column}' 没有有效众数。")
        value = modes.iloc[0]
    elif lowered.startswith("custom:"):
        value = _coerce_custom_value(series, method_text[len("custom:"):])
    else:
        raise ValueError("不支持的填充方法，可选：mean、median、mode、custom:<值>。")

    if pd.isna(value):
        raise ValueError(f"无法计算填充值（字段 '{column}' 可能全部缺失）。")
    result[column] = series.fillna(value)
    return result


# ---------------------------------------------------------------------------
# 异常值处理与 Z-score 标准化
# ---------------------------------------------------------------------------

def handle_outliers(df, column, handling_mode="mark", lower=None, upper=None) -> pd.DataFrame:
    """处理异常值。

    handling_mode:
      - mark：新增 "<字段>_异常标记" 布尔列
      - clip：将异常值替换为边界值
      - missing：将异常值替换为缺失值
      - remove：删除异常值所在行
    lower/upper 为空时使用 IQR 算法计算的边界。
    """
    require_numeric_column(df, column)
    if handling_mode not in OUTLIER_HANDLING_MODES:
        raise ValueError("异常值处理方式仅支持 mark、clip、missing、remove。")
    if lower is None or upper is None:
        auto_lower, auto_upper = get_outlier_bounds(df, column)
        lower = auto_lower if lower is None else lower
        upper = auto_upper if upper is None else upper
    if lower > upper:
        raise ValueError("异常值下界不能大于上界。")

    mask = outlier_mask(df, column, lower, upper)
    result = df.copy()
    if handling_mode == "mark":
        result[f"{column}_异常标记"] = mask.values
    elif handling_mode == "clip":
        result[column] = result[column].clip(lower, upper)
    elif handling_mode == "missing":
        result[column] = result[column].where(~mask)
    else:
        result = result.loc[~mask.values].reset_index(drop=True)
    return result


def zscore_normalize(df, column, threshold) -> pd.DataFrame:
    """Z-score 标准化，新增 "<字段>_zscore" 列，并依据阈值标记 "<字段>_zscore异常" 列。"""
    require_numeric_column(df, column)
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score 阈值必须为正数。")
    series = df[column].astype(float)
    mean = series.mean()
    std = series.std(ddof=0)
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为 0，无法进行 Z-score 标准化。")
    z_values = (series - mean) / std
    result = df.copy()
    result[f"{column}_zscore"] = z_values
    result[f"{column}_zscore异常"] = z_values.abs() > threshold
    return result


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def resolve_delimiter(name):
    """将分隔符名称（auto/comma/semicolon/space/tab）转换为实际字符，auto 返回 None。"""
    if name in DELIMITER_OPTIONS:
        return DELIMITER_OPTIONS[name]
    if name in DELIMITER_PRIORITY:
        return name
    raise ValueError("不支持的分隔符类型。")


def detect_delimiter(text):
    """自动识别文本中最常见的分隔符（逗号/分号/Tab/空格），未发现返回 None。"""
    counts = {d: text.count(d) for d in DELIMITER_PRIORITY}
    best = max(DELIMITER_PRIORITY, key=lambda d: counts[d])
    return best if counts[best] > 0 else None


def split_cell(text, delimiter=None):
    """按分隔符拆分单元格文本，delimiter 为 None 时自动识别。"""
    if delimiter is None:
        delimiter = detect_delimiter(text)
    if delimiter is None:
        parts = [text]
    elif delimiter == " ":
        parts = text.split()
    else:
        parts = text.split(delimiter)
    return [p.strip() for p in parts if p.strip()]


def _mark_text(text, mode):
    if mode == "single":
        return f"'{text}'"
    if mode == "double":
        return f'"{text}"'
    return text


def row_to_column(df, key_column, value_column, connector="_", prefix="", suffix="") -> pd.DataFrame:
    """行转列：按聚合键分组，同一键下的取值依次展开为多列。

    新列名格式：前缀 + 取值字段名 + 连接符 + 序号 + 后缀。
    """
    require_column(df, key_column)
    require_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与取值字段不能相同。")
    work = df[[key_column, value_column]].dropna(subset=[key_column]).reset_index(drop=True)
    if work.empty:
        raise ValueError("没有可用于聚合的有效数据。")
    work["_序号"] = work.groupby(key_column).cumcount() + 1
    wide = work.pivot(index=key_column, columns="_序号", values=value_column)
    wide.columns = [f"{prefix}{value_column}{connector}{int(c)}{suffix}" for c in wide.columns]
    return wide.reset_index()


def column_to_row(df, column, config: TransformationConfig, output_column=None) -> pd.DataFrame:
    """列转行（逐行模式）：逐行拆分字段中的多个值，添加前缀/后缀与文本标记后，用连接符合并为一个字符串。"""
    require_column(df, column)
    if config.text_marking_mode not in TEXT_MARK_MODES:
        raise ValueError("文本标记方式仅支持 none、single、double。")
    delimiter = resolve_delimiter(config.delimiter)
    output = output_column or f"{column}_转换"
    values = []
    for cell in df[column]:
        if pd.isna(cell):
            values.append("")
            continue
        items = split_cell(str(cell), delimiter)
        formatted = [
            _mark_text(f"{config.prefix}{item}{config.suffix}", config.text_marking_mode)
            for item in items
        ]
        values.append(config.connector.join(formatted))
    result = df.copy()
    result[output] = values
    return result


# ---------------------------------------------------------------------------
# 枚举值映射
# ---------------------------------------------------------------------------

def load_mapping_table(path) -> dict:
    """读取映射表（CSV/Excel），第一列为原值，第二列为新值。"""
    if not os.path.isfile(path):
        raise ValueError("映射文件不存在。")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        try:
            table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        except UnicodeDecodeError:
            table = pd.read_csv(path, dtype=str, encoding="gbk")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 .csv、.xlsx、.xls 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射条目。")
    return mapping


def apply_value_mapping(df, column, mapping) -> pd.DataFrame:
    """依据映射表替换字段中的枚举值，未命中的值保持不变。"""
    require_column(df, column)

    def _map(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result = df.copy()
    result[column] = df[column].map(_map)
    return result


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def _map_non_null(series, func):
    return series.map(lambda v: v if pd.isna(v) else func(v))


def format_numeric(df, column, decimal_places=2, number_format="fixed") -> pd.DataFrame:
    """数值格式化：fixed（保留小数）、percent（百分比）、scientific（科学计数法）。"""
    require_numeric_column(df, column)
    if not isinstance(decimal_places, int) or decimal_places < 0 or decimal_places > 10:
        raise ValueError("小数位数必须为 0-10 之间的整数。")
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数值格式仅支持 fixed、percent、scientific。")
    series = df[column]
    result = df.copy()
    if number_format == "fixed":
        result[column] = series.round(decimal_places)
    elif number_format == "percent":
        result[column] = _map_non_null(series, lambda v: f"{float(v) * 100:.{decimal_places}f}%")
    else:
        result[column] = _map_non_null(series, lambda v: f"{float(v):.{decimal_places}e}")
    return result


def validate_date_format(date_format):
    """校验日期格式，返回实际使用的 strftime 格式字符串。"""
    if date_format is None or str(date_format).strip() == "":
        raise ValueError("日期格式不能为空。")
    if str(date_format).lower() in ("iso", "iso8601"):
        return "%Y-%m-%d"
    try:
        datetime(2024, 1, 2, 3, 4, 5).strftime(date_format)
    except ValueError as exc:
        raise ValueError(f"无效的日期格式：{date_format}") from exc
    return date_format


def standardize_dates(df, column, date_format="iso") -> pd.DataFrame:
    """日期标准化：iso 输出 ISO 8601（YYYY-MM-DD），或使用自定义 strftime 格式。无法解析的值保持原样。"""
    require_column(df, column)
    fmt = validate_date_format(date_format)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), df[column])
    return result


def _strip_special(text):
    return re.sub(r"[^\w\s]|_", "", text)


_STRING_FUNCS = {
    "upper": lambda t: t.upper(),
    "lower": lambda t: t.lower(),
    "title": lambda t: t.title(),
    "remove_spaces": lambda t: re.sub(r"\s+", "", t),
    "remove_special": _strip_special,
}


def process_strings(df, column, mode) -> pd.DataFrame:
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    require_column(df, column)
    if mode not in _STRING_FUNCS:
        raise ValueError("字符串处理方式仅支持 upper、lower、title、remove_spaces、remove_special。")
    func = _STRING_FUNCS[mode]
    result = df.copy()
    result[column] = df[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


def apply_formatting_rule(df, rule: FormattingRule) -> pd.DataFrame:
    """依据格式化规则对全部字段执行：枚举映射、数值格式化、日期标准化、字符串处理。"""
    result = df.copy()
    if rule.mapping:
        for col in list(result.columns):
            if ptypes.is_object_dtype(result[col]):
                result = apply_value_mapping(result, col, rule.mapping)

    for col in list(result.columns):
        series = result[col]
        if is_numeric_column(series):
            result = format_numeric(result, col, rule.decimal_places, rule.number_format)
        elif infer_field_type(series) == "date":
            result = standardize_dates(result, col, rule.date_format)
        elif rule.string_processing_mode not in ("", "none"):
            result = process_strings(result, col, rule.string_processing_mode)
    return result

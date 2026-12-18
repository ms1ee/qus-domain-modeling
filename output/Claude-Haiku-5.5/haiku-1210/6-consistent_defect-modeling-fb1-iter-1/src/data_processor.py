"""数据预处理模块。

包括缺失值处理、异常值处理、枚举值替换、数值/日期/字符串格式化、
行列转换、数据拆分以及格式化规则应用等功能。
"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

import pandas as pd

try:
    from .analysis import classify_data_type, is_numeric_series, iqr_bounds
except ImportError:  # 作为顶层模块导入时
    from analysis import classify_data_type, is_numeric_series, iqr_bounds

DATE_FORMATS: Dict[str, str] = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODES: Dict[str, Callable[[str], str]] = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "title": lambda s: s.title(),
    "trim": lambda s: s.strip(),
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "filter_special": lambda s: re.sub(r"[^\w\s]", "", s),
}
DELIMITER_CHOICES = [
    (",", "逗号 ,"),
    (";", "分号 ;"),
    ("|", "竖线 |"),
    (" ", "空格"),
    ("\t", "制表符"),
    ("\n", "换行"),
]
TEXT_MARKS: Dict[str, str] = {"single": "'", "double": '"', "none": ""}


@dataclass
class FormattingRule:
    """格式化规则，用于导出时统一应用。"""

    decimal_places: int = 2
    number_format: str = "none"   # decimal / percent / scientific / none
    date_format: str = "none"     # date / datetime / none
    string_mode: str = "none"     # STRING_MODES 中的键 / none

    def describe(self) -> str:
        return (
            f"小数位={self.decimal_places}，数值格式={self.number_format}，"
            f"日期格式={self.date_format}，字符串处理={self.string_mode}"
        )


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _require_numeric(df: pd.DataFrame, column: str) -> None:
    _check_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值字段。")


def _map_non_null(series: pd.Series, func: Callable[[float], object]) -> pd.Series:
    return series.map(lambda v: v if pd.isna(v) else func(float(v)))


# ----------------------------------------------------------------------
# 缺失值处理
# ----------------------------------------------------------------------
def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """填充字段的缺失值。

    method 可为 "mean"（均值）、"median"（中位数）、"mode"（众数），
    或任意自定义值字符串。均值与中位数仅适用于数值字段；
    众数与自定义值适用于任意字段（数值字段的自定义值会转换为数值）。
    """
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    key = str(method).strip().lower()
    if key in ("mean", "median"):
        _require_numeric(df, column)
        fill = series.mean() if key == "mean" else series.median()
    elif key == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有可用的众数。")
        fill = modes.iloc[0]
    else:
        if is_numeric_series(series):
            try:
                fill = float(method)
            except (TypeError, ValueError) as exc:
                raise ValueError("数值字段的自定义填充值必须为数值。") from exc
        else:
            fill = str(method)
    if not isinstance(fill, str) and pd.isna(fill):
        raise ValueError("无法计算填充值（字段没有有效数据）。")
    result[column] = series.fillna(fill)
    return result


def missing_record_statistics(df: pd.DataFrame) -> Dict[str, float]:
    """按记录维度统计缺失情况（含任一缺失值的记录）。"""
    total = int(len(df))
    with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "total_records": total,
        "records_with_missing": with_missing,
        "complete_records": total - with_missing,
        "missing_record_proportion": float(with_missing / total) if total else 0.0,
    }


def delete_missing_records(df: pd.DataFrame, columns: Optional[List[str]] = None) -> pd.DataFrame:
    """删除含缺失值的记录；可指定只考虑的字段。"""
    subset = None
    if columns:
        for column in columns:
            _check_column(df, column)
        subset = list(columns)
    return df.dropna(subset=subset).reset_index(drop=True)


# ----------------------------------------------------------------------
# 异常值处理与标准化
# ----------------------------------------------------------------------
def zscore_normalize(df: pd.DataFrame, column: str, threshold: float) -> pd.DataFrame:
    """Z-score 标准化，并以阈值标记超出阈值的记录。

    新增列：``<字段>_zscore``（标准化值）与 ``<字段>_z_flag``（|z| > 阈值）。
    """
    _require_numeric(df, column)
    if threshold <= 0:
        raise ValueError("Z-score阈值必须大于0。")
    values = df[column].astype(float)
    mean = values.mean()
    std = values.std(ddof=0)
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为0或没有有效数据，无法进行Z-score标准化。")
    z = (values - mean) / std
    result = df.copy()
    result[f"{column}_zscore"] = z.round(6)
    result[f"{column}_z_flag"] = z.abs() > threshold
    return result


def handle_outliers(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """处理 IQR 异常值。

    mode="mark"：新增布尔列 ``<字段>_outlier`` 标记异常值；
    mode="replace"：将异常值替换为 IQR 上下界。
    """
    _require_numeric(df, column)
    if mode not in ("mark", "replace"):
        raise ValueError("异常值处理方式必须为 mark（标记）或 replace（替换）。")
    lower, upper = iqr_bounds(df[column])
    result = df.copy()
    if mode == "mark":
        mask = (df[column] < lower) | (df[column] > upper)
        result[f"{column}_outlier"] = mask.fillna(False).astype(bool)
    else:
        result[column] = df[column].clip(lower=lower, upper=upper)
    return result


# ----------------------------------------------------------------------
# 枚举值替换
# ----------------------------------------------------------------------
def parse_mapping_text(text: str) -> Dict[str, str]:
    """解析用户输入的映射规则，如 ``a=1;b=2``。"""
    mapping: Dict[str, str] = {}
    for part in re.split(r"[;,，；\n]", text):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射项 '{part}' 格式错误，应为 原值=新值。")
        key, value = part.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"映射项 '{part}' 的原值不能为空。")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("映射规则不能为空。")
    return mapping


def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """按映射替换枚举值。"""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射规则不能为空。")
    result = df.copy()

    def replace(value):
        if pd.isna(value):
            return value
        key = str(value)
        if key in mapping:
            return mapping[key]
        if isinstance(value, float) and value.is_integer() and str(int(value)) in mapping:
            return mapping[str(int(value))]
        return value

    result[column] = result[column].map(replace)
    return result


# ----------------------------------------------------------------------
# 格式化
# ----------------------------------------------------------------------
def format_numbers(
    df: pd.DataFrame, columns: List[str], decimal_places: int, number_format: str
) -> pd.DataFrame:
    """数值格式化：普通小数（四舍五入）、百分比或科学计数法。"""
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数值格式仅支持 decimal、percent、scientific。")
    if decimal_places < 0:
        raise ValueError("小数位数不能为负数。")
    result = df.copy()
    for column in columns:
        _require_numeric(result, column)
        if number_format == "decimal":
            result[column] = result[column].round(decimal_places)
        elif number_format == "percent":
            result[column] = _map_non_null(
                result[column], lambda x: f"{x * 100:.{decimal_places}f}%"
            )
        else:
            result[column] = _map_non_null(
                result[column], lambda x: f"{x:.{decimal_places}e}"
            )
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "date") -> pd.DataFrame:
    """将日期字段统一为 ISO 8601 格式；无法解析的值保持原样。"""
    _check_column(df, column)
    if date_format not in DATE_FORMATS:
        raise ValueError("日期格式仅支持 date（YYYY-MM-DD）或 datetime（YYYY-MM-DDTHH:MM:SS）。")
    series = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    text = parsed.dt.strftime(DATE_FORMATS[date_format])
    result = df.copy()
    result[column] = text.where(parsed.notna(), series.astype(object))
    return result


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式不受支持。")
    func = STRING_MODES[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: func(v) if isinstance(v, str) else v)
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """按格式化规则处理整张表（数值、日期、文本字段）。"""
    result = df.copy()
    types = {column: classify_data_type(df[column]) for column in df.columns}
    for column in df.columns:
        kind = types[column]
        if kind == "数值" and rule.number_format in NUMBER_FORMATS:
            result = format_numbers(result, [column], rule.decimal_places, rule.number_format)
        elif kind == "日期" and rule.date_format in DATE_FORMATS:
            result = standardize_dates(result, column, rule.date_format)
        elif kind == "文本" and rule.string_mode in STRING_MODES:
            result = process_strings(result, column, rule.string_mode)
    return result


# ----------------------------------------------------------------------
# 行列转换
# ----------------------------------------------------------------------
def _wrap_text(text: str, mark_mode: str) -> str:
    if mark_mode not in TEXT_MARKS:
        raise ValueError("文本标记方式仅支持 single（单引号）、double（双引号）、none（不加标记）。")
    mark = TEXT_MARKS[mark_mode]
    return f"{mark}{text}{mark}"


def row_to_column(
    df: pd.DataFrame,
    key_column: str,
    value_column: str,
    delimiter: str = ",",
    connector: str = "",
    prefix: str = "",
    suffix: str = "",
) -> pd.DataFrame:
    """行转列：按键字段分组，将值字段汇总为一个单元格。

    每个值形成 ``前缀+值+后缀``，值之间以 ``分隔符+连接符`` 连接。
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("键字段与值字段不能相同。")
    if delimiter not in [value for value, _ in DELIMITER_CHOICES]:
        raise ValueError("分隔符不受支持。")
    separator = delimiter + connector
    result_column = f"{value_column}_合并"
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        items = [f"{prefix}{value}{suffix}" for value in group[value_column].dropna()]
        rows.append({key_column: key, result_column: separator.join(items)})
    return pd.DataFrame(rows, columns=[key_column, result_column])


def column_to_row(
    df: pd.DataFrame,
    columns: List[str],
    connector: str = "",
    prefix: str = "",
    suffix: str = "",
    text_mark: str = "none",
) -> pd.DataFrame:
    """列转行（逐行模式）：每行将所选字段的值合并为一个字符串。

    分隔符固定为逗号；值之间以 ``,+连接符`` 连接；每个值形成
    ``前缀+标记(值)+后缀``，标记为单引号、双引号或不加标记。
    """
    if not columns:
        raise ValueError("请至少选择一个字段。")
    for column in columns:
        _check_column(df, column)
    separator = "," + connector
    results = []
    for row in df[columns].itertuples(index=False, name=None):
        items = []
        for value in row:
            text = "" if pd.isna(value) else str(value)
            items.append(f"{prefix}{_wrap_text(text, text_mark)}{suffix}")
        results.append(separator.join(items))
    return pd.DataFrame({"合并结果": results})


# ----------------------------------------------------------------------
# 数据拆分
# ----------------------------------------------------------------------
def split_by_field(df: pd.DataFrame, field: str) -> Dict[str, pd.DataFrame]:
    """按字段取值拆分数据集，返回 {字段值: 子数据集}。"""
    _check_column(df, field)
    keys = df[field].map(lambda v: "未知" if pd.isna(v) else str(v))
    return {str(key): group.reset_index(drop=True) for key, group in df.groupby(keys, sort=True)}

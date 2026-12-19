"""数据格式化模块：映射替换、数值格式化、日期标准化、字符串处理，以及缺失值填充。"""
from __future__ import annotations

import re
import warnings
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

import pandas as pd

from data_io import infer_data_type, to_numeric_series
from validators import ValidationError

NUMBER_FORMAT_LABELS = {
    "decimal": "小数位数（四舍五入）",
    "percent": "百分比",
    "scientific": "科学计数法",
}
STRING_MODE_LABELS = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "trim": "去除首尾空格",
    "remove_spaces": "去除所有空格",
    "filter_special": "过滤特殊字符",
}
ISO_DATE_PATTERN = "%Y-%m-%d"


@dataclass
class FormattingRule:
    """格式化规则（可用于导出前批量格式化）。"""

    decimal_places: int = 2
    number_format: Optional[str] = None
    date_pattern: Optional[str] = None
    string_processing_mode: Optional[str] = None
    mapping_path: Optional[str] = None
    mapping_column: Optional[str] = None
    mapping: Dict[str, str] = field(default_factory=dict)

    def describe(self) -> str:
        parts = [
            f"小数位数={self.decimal_places}",
            f"数值格式={NUMBER_FORMAT_LABELS.get(self.number_format or '', '不设置')}",
            f"日期格式={self.date_pattern or '不设置'}",
            f"字符串处理={STRING_MODE_LABELS.get(self.string_processing_mode or '', '不设置')}",
            f"映射字段={self.mapping_column or '不设置'}（映射条目 {len(self.mapping)} 条）",
        ]
        return "；".join(parts)


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValidationError(f"字段不存在：{column}")


def load_mapping_table(file_path: str) -> Dict[str, str]:
    """读取映射表（csv/xlsx）。第一行为表头，第一列为原值，第二列为目标值。"""
    path = Path(file_path)
    if not path.is_file():
        raise ValidationError("映射文件不存在")
    suffix = path.suffix.lower()
    try:
        if suffix == ".csv":
            try:
                frame = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
            except UnicodeDecodeError:
                frame = pd.read_csv(path, dtype=str, encoding="gbk")
        elif suffix in (".xlsx", ".xls"):
            frame = pd.read_excel(path, dtype=str)
        else:
            raise ValidationError("映射文件仅支持 csv、xlsx、xls 格式")
    except ValidationError:
        raise
    except Exception as exc:
        raise ValidationError(f"读取映射文件失败：{exc}") from exc
    if frame.shape[1] < 2:
        raise ValidationError("映射文件至少需要两列：原值、目标值")
    frame = frame.iloc[:, :2]
    frame.columns = ["source", "target"]
    frame = frame.dropna(subset=["source"])
    mapping = {
        str(src).strip(): ("" if pd.isna(tgt) else str(tgt).strip())
        for src, tgt in zip(frame["source"], frame["target"])
    }
    if not mapping:
        raise ValidationError("映射文件中没有有效的映射条目")
    return mapping


def replace_by_mapping(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """枚举值替换：依据映射表将字段中的原值替换为目标值，未匹配的保持不变。"""
    _check_column(df, column)
    result = df.copy()
    result[column] = df[column].map(
        lambda v: mapping.get(str(v).strip(), v) if not pd.isna(v) else v
    )
    return result


def format_numbers(df: pd.DataFrame, column: str, decimals: int = 2, number_format: str = "decimal") -> pd.DataFrame:
    """数值格式化：小数位数（decimal）、百分比（percent）或科学计数法（scientific）。"""
    _check_column(df, column)
    numeric = to_numeric_series(df[column])
    if numeric is None:
        raise ValidationError(f"字段“{column}”不是数值型字段")
    if decimals < 0 or decimals > 10:
        raise ValidationError("小数位数应在 0 到 10 之间")
    result = df.copy()
    if number_format == "decimal":
        result[column] = numeric.round(decimals)
    elif number_format == "percent":
        result[column] = numeric.map(
            lambda v: None if pd.isna(v) else f"{v * 100:.{decimals}f}%"
        )
    elif number_format == "scientific":
        result[column] = numeric.map(
            lambda v: None if pd.isna(v) else f"{v:.{decimals}e}"
        )
    else:
        raise ValidationError("不支持的数值格式")
    return result


def _format_date_value(value, fmt: str):
    if pd.isna(value):
        return None
    if isinstance(value, datetime):
        ts = pd.Timestamp(value)
    else:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                ts = pd.to_datetime(str(value).strip(), errors="coerce")
        except (ValueError, OverflowError, TypeError):
            ts = pd.NaT
    if pd.isna(ts):
        return str(value)
    return ts.strftime(fmt)


def standardize_dates(df: pd.DataFrame, column: str, pattern: Optional[str] = None) -> pd.DataFrame:
    """日期标准化：按 ISO 8601（默认 %Y-%m-%d）或自定义格式输出，无法解析的值保留原样。"""
    _check_column(df, column)
    fmt = ISO_DATE_PATTERN if not pattern else pattern
    result = df.copy()
    result[column] = df[column].map(lambda v: _format_date_value(v, fmt))
    return result


_STRING_FUNCS = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "title": lambda s: s.title(),
    "trim": lambda s: s.strip(),
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "filter_special": lambda s: re.sub(r"[^\w\s]", "", s),
}


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、空格处理、特殊字符过滤。"""
    _check_column(df, column)
    if mode not in _STRING_FUNCS:
        raise ValidationError("不支持的字符串处理方式")
    func = _STRING_FUNCS[mode]
    result = df.copy()
    result[column] = df[column].map(lambda v: func(v) if isinstance(v, str) else v)
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """按格式化规则批量处理数据：映射替换、数值格式、日期格式、字符串处理。"""
    result = df
    if rule.mapping_column and rule.mapping:
        result = replace_by_mapping(result, rule.mapping_column, rule.mapping)
    for column in list(result.columns):
        data_type = infer_data_type(result[column])
        if data_type == "numerical" and rule.number_format:
            result = format_numbers(result, column, rule.decimal_places, rule.number_format)
        elif data_type == "date" and rule.date_pattern:
            result = standardize_dates(result, column, rule.date_pattern)
        elif data_type == "categorical" and rule.string_processing_mode:
            if result[column].map(lambda v: isinstance(v, str)).any():
                result = process_strings(result, column, rule.string_processing_mode)
    return result


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """缺失值处理。method 取值：
    - "drop"：删除该字段为缺失值的记录
    - "mean" / "median"：数值字段的均值 / 中位数填充
    - "mode"：众数填充
    - "ffill" / "bfill"：前向 / 后向填充
    - "zero"：填充为 0
    - "const:<值>"：用自定义常量填充
    返回处理后的 DataFrame（原 df 不被修改）。
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    result = df.copy()
    series = result[column]
    text = str(method).strip()
    key = text.lower()

    if key == "drop":
        return result.dropna(subset=[column])

    if key in ("mean", "median"):
        numeric = to_numeric_series(series)
        if numeric is None:
            label = "均值" if key == "mean" else "中位数"
            raise ValueError(f"字段“{column}”不是数值型，无法使用{label}填充")
        valid = numeric.dropna()
        if valid.empty:
            raise ValueError(f"字段“{column}”全部为缺失值，无法计算填充值")
        fill_value = valid.mean() if key == "mean" else valid.median()
        result[column] = numeric.fillna(fill_value)
        return result

    if key == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError(f"字段“{column}”全部为缺失值，无法计算众数")
        result[column] = series.fillna(modes.iloc[0])
        return result

    if key == "ffill":
        result[column] = series.ffill()
        return result

    if key == "bfill":
        result[column] = series.bfill()
        return result

    if key == "zero":
        result[column] = series.fillna(0)
        return result

    if key.startswith("const:"):
        raw_value = text[len("const:"):]
        fill: object = raw_value
        numeric = to_numeric_series(series)
        if numeric is not None and raw_value != "":
            try:
                fill = float(raw_value)
            except ValueError:
                fill = raw_value
        result[column] = series.fillna(fill)
        return result

    raise ValueError(f"不支持的缺失值填充方法：{method}")

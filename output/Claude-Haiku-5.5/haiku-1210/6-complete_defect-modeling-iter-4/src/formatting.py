"""Formatting rules: enumerated value mapping, numeric formatting, date standardization and string processing."""
import os
import re
import warnings
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import pandas as pd

from src.analysis import is_numerical_series

NUMBER_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d", "%d/%m/%Y", "%Y年%m月%d日")


def _check_column(df: pd.DataFrame, column: Any) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def load_mapping_table(path: str) -> Dict[str, str]:
    """Load an enumerated-value mapping table: first column original value, second column new value."""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 .xlsx、.xls 或 .csv 格式")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：第一列为原值，第二列为新值")
    mapping: Dict[str, str] = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射记录")
    return mapping


def apply_mapping(df: pd.DataFrame, column: Any, mapping: Dict[str, str]) -> pd.DataFrame:
    """Replace enumerated values using mapping; unmapped values are kept."""
    _check_column(df, column)
    result = df.copy()

    def _map(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result[column] = result[column].map(_map)
    return result


def format_numeric(df: pd.DataFrame, column: Any, decimal_places: int = 2, mode: str = "decimal") -> pd.DataFrame:
    """Format numbers as rounded decimals, percentages or scientific notation."""
    _check_column(df, column)
    if mode not in NUMBER_MODES:
        raise ValueError(f"不支持的数值格式: {mode}")
    if not 0 <= int(decimal_places) <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间")
    dp = int(decimal_places)
    result = df.copy()
    values = pd.to_numeric(result[column], errors="coerce")
    if mode == "decimal":
        result[column] = values.round(dp)
    elif mode == "percent":
        result[column] = values.map(lambda v: "" if pd.isna(v) else f"{v * 100:.{dp}f}%")
    else:
        result[column] = values.map(lambda v: "" if pd.isna(v) else f"{v:.{dp}e}")
    return result


def standardize_dates(df: pd.DataFrame, column: Any, date_format: str = "%Y-%m-%d") -> pd.DataFrame:
    """Convert date values to a unified format; unparseable values are kept unchanged."""
    _check_column(df, column)
    result = df.copy()
    original = result[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    result[column] = formatted.where(parsed.notna(), original)
    return result


def process_strings(df: pd.DataFrame, column: Any, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal and special character filtering."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式: {mode}")
    result = df.copy()

    def _convert(value):
        if pd.isna(value):
            return value
        text = str(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "strip":
            return text.strip()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^\w\s]", "", text)

    result[column] = result[column].map(_convert)
    return result


@dataclass
class FormattingConfig:
    """Configured formatting rules applied to the data or during export."""
    decimal_places: int = 2
    number_mode: str = "decimal"
    date_format: str = "%Y-%m-%d"
    string_mode: Optional[str] = None
    numeric_columns: List[Any] = field(default_factory=list)
    date_columns: List[Any] = field(default_factory=list)
    string_columns: List[Any] = field(default_factory=list)
    mappings: Dict[Any, Dict[str, str]] = field(default_factory=dict)

    def is_empty(self) -> bool:
        return not (self.mappings or self.numeric_columns or self.date_columns
                    or (self.string_columns and self.string_mode))

    def describe(self) -> str:
        if self.is_empty():
            return "当前未配置任何格式化规则"
        lines = []
        if self.mappings:
            lines.append("映射替换: " + ", ".join(f"{c}({len(t)}条)" for c, t in self.mappings.items()))
        if self.numeric_columns:
            lines.append(f"数值格式化: {', '.join(str(c) for c in self.numeric_columns)}  "
                         f"小数位数={self.decimal_places}  方式={self.number_mode}")
        if self.date_columns:
            lines.append(f"日期标准化: {', '.join(str(c) for c in self.date_columns)}  格式={self.date_format}")
        if self.string_columns and self.string_mode:
            lines.append(f"字符串处理: {', '.join(str(c) for c in self.string_columns)}  模式={self.string_mode}")
        return "\n".join(lines)


def apply_format_config(df: pd.DataFrame, config: FormattingConfig) -> pd.DataFrame:
    """Apply all configured rules to a copy of df: mapping, dates, strings, then numbers."""
    result = df.copy()
    for column, table in config.mappings.items():
        if column in result.columns:
            result = apply_mapping(result, column, table)
    for column in config.date_columns:
        if column in result.columns:
            result = standardize_dates(result, column, config.date_format)
    if config.string_mode:
        for column in config.string_columns:
            if column in result.columns:
                result = process_strings(result, column, config.string_mode)
    for column in config.numeric_columns:
        if column in result.columns:
            result = format_numeric(result, column, config.decimal_places, config.number_mode)
    return result

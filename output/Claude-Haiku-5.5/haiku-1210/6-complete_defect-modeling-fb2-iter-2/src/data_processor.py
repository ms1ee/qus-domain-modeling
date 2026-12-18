"""数据预处理模块：缺失值处理、枚举值替换、行列转换、数据格式化、字符串处理与异常值/标准化处理。"""
from __future__ import annotations

import os
import re
import warnings
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from analysis import (
    compute_iqr_bounds,
    infer_data_type,
    require_columns,
    require_numeric,
)

FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero")
NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "remove_spaces", "filter_special")
TEXT_MARKS = ("none", "single", "double")
OUTLIER_MODES = ("mark", "clip", "nan", "median")


# ---------------------------------------------------------------------------
# 元数据
# ---------------------------------------------------------------------------

def field_metadata(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """返回每个字段的名称、数据类型与缺失值比例。"""
    return [
        {
            "name": str(col),
            "dataType": infer_data_type(df[col]),
            "missingValueRatio": float(df[col].isna().mean()),
        }
        for col in df.columns
    ]


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def missing_value_statistics(df: pd.DataFrame) -> Dict[str, Dict[Any, float]]:
    """缺失值统计：byField 为字段缺失比例；byRecord 为记录（0 起始行位置）缺失比例。"""
    by_field = {str(col): float(df[col].isna().mean()) for col in df.columns}
    row_ratio = df.isna().mean(axis=1).to_numpy() if len(df.columns) else np.zeros(len(df))
    by_record = {int(i): float(r) for i, r in enumerate(row_ratio)}
    return {"byField": by_field, "byRecord": by_record}


def delete_missing_rows(df: pd.DataFrame, subset: Optional[Sequence[str]] = None) -> pd.DataFrame:
    """删除含缺失值的记录；subset 为空时检查所有字段。"""
    if subset:
        require_columns(df, subset)
    return df.dropna(subset=list(subset) if subset else None).reset_index(drop=True)


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """
    使用指定方法填充字段缺失值，返回新的 DataFrame。
    method: mean / median / mode / ffill / bfill / zero
    """
    require_columns(df, [column])
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法: {method}，可选: {', '.join(FILL_METHODS)}")
    result = df.copy()
    series = result[column]
    if method == "mean":
        result[column] = series.fillna(require_numeric(df, column).mean())
    elif method == "median":
        result[column] = series.fillna(require_numeric(df, column).median())
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError(f"字段 '{column}' 没有可用的众数（全部为缺失值）")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    else:
        result[column] = series.fillna(0)
    return result


def fill_missing_with_value(df: pd.DataFrame, column: str, value: Any) -> pd.DataFrame:
    """使用自定义常量填充字段缺失值。"""
    require_columns(df, [column])
    fill: Any = value
    if pd.api.types.is_numeric_dtype(df[column]):
        try:
            fill = float(value)
        except (TypeError, ValueError):
            raise ValueError("数值字段的填充常量必须为数字")
    result = df.copy()
    result[column] = df[column].fillna(fill)
    return result


# ---------------------------------------------------------------------------
# 异常值处理与标准化
# ---------------------------------------------------------------------------

def handle_outliers(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """
    IQR 异常值处理。
    mark: 新增 "<字段>_outlier" 标记列；clip: 截断至 IQR 边界；
    nan: 异常值置空；median: 异常值替换为中位数。
    """
    if mode not in OUTLIER_MODES:
        raise ValueError(f"不支持的异常值处理方式: {mode}")
    series = require_numeric(df, column)
    lower, upper, _, _ = compute_iqr_bounds(df, column)
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    result = df.copy()
    if mode == "mark":
        result[f"{column}_outlier"] = mask
    elif mode == "clip":
        result[column] = series.clip(lower, upper)
    elif mode == "nan":
        result[column] = series.mask(mask)
    else:
        result[column] = series.mask(mask, series.median())
    return result


def zscore_normalize(df: pd.DataFrame, column: str) -> Tuple[pd.DataFrame, Dict[str, float]]:
    """Z-score 标准化，新增列 "<字段>_zscore"，返回 (新DataFrame, {mean, standardDeviation})。"""
    series = require_numeric(df, column)
    mean = float(series.mean())
    std = float(series.std())
    if not np.isfinite(std) or std == 0 or not np.isfinite(mean):
        raise ValueError("字段标准差为 0 或没有有效数据，无法进行 Z-score 标准化")
    result = df.copy()
    result[f"{column}_zscore"] = (series - mean) / std
    return result, {"mean": mean, "standardDeviation": std}


# ---------------------------------------------------------------------------
# 枚举值替换
# ---------------------------------------------------------------------------

def load_mapping_table(path: str) -> Dict[str, str]:
    """读取映射表（csv/xlsx），第一列为原值，第二列为新值。"""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        try:
            table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        except UnicodeDecodeError:
            table = pd.read_csv(path, dtype=str, encoding="gbk")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 .csv / .xlsx / .xls 格式")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）")
    table = table.iloc[:, :2].dropna(how="any")
    mapping = {str(k).strip(): str(v).strip() for k, v in zip(table.iloc[:, 0], table.iloc[:, 1])}
    if not mapping:
        raise ValueError("映射表中没有有效的键值对")
    return mapping


def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """按映射表替换枚举值，未出现在映射表中的值保持不变。"""
    require_columns(df, [column])
    if not mapping:
        raise ValueError("映射表为空，无法进行替换")
    result = df.copy()
    result[column] = df[column].map(
        lambda v: mapping.get(str(v).strip(), v) if pd.notna(v) else v
    )
    return result


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def apply_text_mark(value: Any, mode: str) -> str:
    """文本标记：none 无标记；single 单引号；double 双引号。"""
    text = str(value)
    if mode == "single":
        return f"'{text}'"
    if mode == "double":
        return f'"{text}"'
    return text


def row_to_column(
    df: pd.DataFrame,
    key_column: str,
    value_column: str,
    delimiter: str = ",",
    connector: str = "",
    prefix: str = "",
    suffix: str = "",
) -> pd.DataFrame:
    """
    行转列（按键聚合）：按 key_column 分组，将 value_column 的值逐项加前缀/后缀后以 delimiter 合并，
    合并结果为 "键 + connector + 合并内容"。返回列 [key_column, value_column]。
    """
    require_columns(df, [key_column, value_column])
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        items = [f"{prefix}{v}{suffix}" for v in group[value_column].dropna()]
        rows.append({key_column: key, value_column: f"{key}{connector}{delimiter.join(items)}"})
    return pd.DataFrame(rows, columns=[key_column, value_column])


def column_to_row(
    df: pd.DataFrame,
    columns: Sequence[str],
    delimiter: str = ",",
    connector: str = "",
    prefix: str = "",
    suffix: str = "",
    text_mark: str = "none",
) -> pd.DataFrame:
    """
    列转行（逐行模式）：每条记录生成一段文本，每个选中字段形成
    "前缀 + 字段名 + connector + 标记后的值 + 后缀"，以 delimiter 连接。
    返回列 ["序号", "文本"]。
    """
    require_columns(df, columns)
    if text_mark not in TEXT_MARKS:
        raise ValueError(f"不支持的文本标记方式: {text_mark}")
    texts: List[str] = []
    for _, row in df[list(columns)].iterrows():
        pieces = []
        for col in columns:
            value = row[col]
            if pd.isna(value):
                continue
            pieces.append(f"{prefix}{col}{connector}{apply_text_mark(value, text_mark)}{suffix}")
        texts.append(delimiter.join(pieces))
    return pd.DataFrame({"序号": range(1, len(texts) + 1), "文本": texts}, columns=["序号", "文本"])


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def format_numeric_columns(
    df: pd.DataFrame,
    columns: Sequence[str],
    decimal_places: int,
    number_format: str = "decimal",
) -> pd.DataFrame:
    """数值格式化：decimal 保留小数位；percent 输出百分比字符串；scientific 输出科学计数法字符串。"""
    if number_format not in NUMBER_FORMATS:
        raise ValueError(f"不支持的数值格式: {number_format}")
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 15:
        raise ValueError("小数位数必须是 0 到 15 之间的整数")
    require_columns(df, columns)
    result = df.copy()
    for col in columns:
        series = require_numeric(df, col)
        if number_format == "decimal":
            result[col] = series.round(decimal_places)
        elif number_format == "percent":
            result[col] = series.map(
                lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimal_places}f}%"
            )
        else:
            result[col] = series.map(
                lambda v: np.nan if pd.isna(v) else f"{v:.{decimal_places}e}"
            )
    return result


def standardize_dates(df: pd.DataFrame, columns: Sequence[str], date_format: str) -> pd.DataFrame:
    """日期标准化：无法解析的值保持原样。"""
    require_columns(df, columns)
    result = df.copy()
    for col in columns:
        original = df[col]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(original, errors="coerce")
        formatted = parsed.dt.strftime(date_format)
        result[col] = formatted.where(parsed.notna(), original)
    return result


def process_strings(df: pd.DataFrame, columns: Sequence[str], mode: str) -> pd.DataFrame:
    """字符串处理：upper/lower/title 大小写转换；remove_spaces 去除空格；filter_special 过滤特殊字符。"""
    funcs = {
        "upper": lambda s: s.upper(),
        "lower": lambda s: s.lower(),
        "title": lambda s: s.title(),
        "remove_spaces": lambda s: re.sub(r"\s+", "", s),
        "filter_special": lambda s: re.sub(r"[^0-9A-Za-z\u4e00-\u9fff\s]", "", s),
    }
    if mode not in funcs:
        raise ValueError(f"不支持的字符串处理方式: {mode}")
    require_columns(df, columns)
    func = funcs[mode]
    result = df.copy()
    for col in columns:
        result[col] = df[col].map(lambda v: func(v) if isinstance(v, str) else v)
    return result


def default_formatting_rule() -> Dict[str, Any]:
    """默认格式化规则（FormattingRule）。"""
    return {
        "decimalPlaces": None,
        "numberFormat": "decimal",
        "dateFormat": None,
        "stringProcessingMode": None,
    }


def apply_formatting_rule(df: pd.DataFrame, rule: Dict[str, Any]) -> pd.DataFrame:
    """按格式化规则处理整个数据集（数值、日期、字符串字段）。"""
    numeric_cols = [c for c in df.columns if infer_data_type(df[c]) == "numerical"]
    date_cols = [c for c in df.columns if infer_data_type(df[c]) == "date"]
    string_cols = [
        c for c in df.columns
        if c not in numeric_cols and c not in date_cols
        and not pd.api.types.is_numeric_dtype(df[c])
    ]
    result = df.copy()
    decimals = rule.get("decimalPlaces")
    number_format = rule.get("numberFormat") or "decimal"
    if numeric_cols and (decimals is not None or number_format != "decimal"):
        result = format_numeric_columns(
            result, numeric_cols, 2 if decimals is None else decimals, number_format
        )
    if date_cols and rule.get("dateFormat"):
        result = standardize_dates(result, date_cols, rule["dateFormat"])
    if string_cols and rule.get("stringProcessingMode"):
        result = process_strings(result, string_cols, rule["stringProcessingMode"])
    return result

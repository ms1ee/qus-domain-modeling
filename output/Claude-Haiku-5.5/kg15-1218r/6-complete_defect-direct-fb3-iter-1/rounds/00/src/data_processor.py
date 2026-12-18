"""数据格式操作、缺失值处理、数据清洗与格式化规则应用模块。"""
from __future__ import annotations

import os
import re
import warnings
from typing import Any

import pandas as pd

from src.analysis import iqr_bounds, outlier_mask

MISSING_FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero")
MARK_MODES = ("none", "single", "double")
NUMERIC_FORMAT_MODES = ("decimal", "percent", "scientific")
OUTLIER_ACTIONS = ("mark", "replace_median", "clip", "remove")


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _to_numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """使用指定方法填充字段缺失值，返回填充后的新DataFrame。

    method 可选：mean（均值）、median（中位数）、mode（众数）、
    ffill（前向填充）、bfill（后向填充）、zero（填充0）。
    """
    _check_column(df, column)
    if method not in MISSING_FILL_METHODS:
        raise ValueError(f"不支持的填充方式：{method}")

    out = df.copy()
    series = out[column]

    if method in ("mean", "median"):
        num = _to_numeric(series)
        if num.dropna().empty:
            raise ValueError("该字段没有可用于计算的数值")
        fill_value = num.mean() if method == "mean" else num.median()
        out[column] = num.fillna(fill_value)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有可用的众数")
        out[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        out[column] = series.ffill()
    elif method == "bfill":
        out[column] = series.bfill()
    else:
        out[column] = series.fillna(0)
    return out


def delete_missing(df: pd.DataFrame, column: str | None = None) -> pd.DataFrame:
    """删除缺失值记录。column 为空时删除任一字段缺失的记录，否则仅考虑指定字段。"""
    if column is not None:
        _check_column(df, column)
        result = df.dropna(subset=[column])
    else:
        result = df.dropna()
    return result.reset_index(drop=True)


def missing_statistics(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """缺失值统计。

    返回 (按字段统计表, 按记录统计表)。
    """
    total = len(df)
    if total == 0:
        raise ValueError("数据为空，无法统计缺失值")

    miss = df.isna().sum()
    field_stats = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数量": miss.to_numpy(),
        "缺失比例(%)": (miss.to_numpy() / total * 100).round(2),
    })

    per_row = df.isna().sum(axis=1)
    dist = per_row.value_counts().sort_index()
    record_stats = pd.DataFrame({
        "缺失字段数": [int(i) for i in dist.index],
        "记录数": dist.to_numpy(),
        "占比(%)": (dist.to_numpy() / total * 100).round(2),
    })
    return field_stats, record_stats


# ---------------------------------------------------------------------------
# 枚举值替换
# ---------------------------------------------------------------------------

def load_mapping_file(path: str) -> dict[str, str]:
    """读取映射表（csv/xlsx/xls），第一列为原值，第二列为新值。"""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str)
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 .csv、.xlsx、.xls 格式")

    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、新值")

    table = table.iloc[:, :2].dropna(subset=[table.columns[0]])
    mapping: dict[str, str] = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        k = str(key).strip()
        if not k:
            continue
        mapping[k] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系")
    return mapping


def replace_by_mapping(df: pd.DataFrame, column: str, mapping: dict) -> pd.DataFrame:
    """按映射表替换字段中的枚举值，未匹配的值保持不变。"""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射表为空")
    str_mapping = {str(k).strip(): v for k, v in mapping.items()}

    def _map(value: Any) -> Any:
        if pd.isna(value):
            return value
        return str_mapping.get(str(value).strip(), value)

    out = df.copy()
    out[column] = out[column].map(_map)
    return out


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def format_numeric(df: pd.DataFrame, column: str, mode: str = "decimal", decimals: int = 2) -> pd.DataFrame:
    """数值格式化。

    mode: decimal（保留小数位）、percent（百分比字符串）、scientific（科学计数法字符串）。
    """
    _check_column(df, column)
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError(f"不支持的数值格式化方式：{mode}")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 15:
        raise ValueError("小数位数必须为 0 到 15 之间的整数")

    out = df.copy()
    num = _to_numeric(out[column])
    if mode == "decimal":
        out[column] = num.round(decimals)
    elif mode == "percent":
        out[column] = num.map(
            lambda x: f"{x * 100:.{decimals}f}%" if pd.notna(x) else None
        )
    else:
        out[column] = num.map(
            lambda x: f"{x:.{decimals}e}" if pd.notna(x) else None
        )
    return out


def standardize_dates(df: pd.DataFrame, column: str, fmt: str = "%Y-%m-%d") -> pd.DataFrame:
    """日期标准化：解析为日期后按指定格式输出字符串，无法解析的置为空。"""
    _check_column(df, column)
    try:
        pd.Timestamp("2000-01-01").strftime(fmt)
    except ValueError as exc:
        raise ValueError(f"无效的日期格式：{fmt}") from exc

    out = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(out[column], errors="coerce")
    out[column] = parsed.map(lambda d: d.strftime(fmt) if pd.notna(d) else None)
    return out


def _filter_special(text: str) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", text)


STRING_FUNCS = {
    "upper": str.upper,
    "lower": str.lower,
    "title": str.title,
    "strip": str.strip,
    "remove_spaces": lambda t: re.sub(r"\s+", "", t),
    "filter_special": _filter_special,
}


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理。

    mode: upper / lower / title / strip / remove_spaces / filter_special
    """
    _check_column(df, column)
    if mode not in STRING_FUNCS:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    func = STRING_FUNCS[mode]
    out = df.copy()
    out[column] = out[column].map(lambda v: func(str(v)) if pd.notna(v) else v)
    return out


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def row_to_column(
    df: pd.DataFrame,
    key_column: str,
    value_column: str,
    delimiter: str = ",",
    connector: str = "",
    prefix: str = "",
    suffix: str = "",
) -> pd.DataFrame:
    """行转列：按聚合键分组，将值字段合并为一个字符串。

    每个值的格式为 prefix + 值 + suffix，值之间使用 delimiter 连接；
    每个键的输出为 键 + connector + 合并结果。返回仅含“合并结果”列的DataFrame。
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同")

    sub = df[[key_column, value_column]].dropna(subset=[key_column, value_column])
    if sub.empty:
        raise ValueError("没有可用于合并的数据")

    results = []
    for key, group in sub.groupby(key_column, sort=False):
        items = [f"{prefix}{v}{suffix}" for v in group[value_column]]
        merged = delimiter.join(items)
        results.append(f"{key}{connector}{merged}")
    return pd.DataFrame({"合并结果": results})


def column_to_row(
    df: pd.DataFrame,
    column: str,
    mark: str = "none",
    split_delimiter: str | None = None,
    prefix: str = "",
    suffix: str = "",
    connector: str = "",
) -> pd.DataFrame:
    """列转行（逐行模式）：每个单元格（或按分隔符拆分后的片段）输出为一行。

    mark: none（不加标记）、single（单引号）、double（双引号）。
    connector 会追加在除最后一行以外的每一行末尾。
    返回仅含“结果”列的DataFrame。
    """
    _check_column(df, column)
    if mark not in MARK_MODES:
        raise ValueError(f"不支持的文本标记方式：{mark}")

    parts: list[str] = []
    for value in df[column]:
        if pd.isna(value):
            continue
        text = str(value)
        pieces = text.split(split_delimiter) if split_delimiter else [text]
        for piece in pieces:
            piece = piece.strip()
            if piece:
                parts.append(piece)
    if not parts:
        raise ValueError("没有可转换的数据")

    wrapped = []
    total = len(parts)
    for idx, piece in enumerate(parts):
        if mark == "single":
            core = f"'{piece}'"
        elif mark == "double":
            core = f'"{piece}"'
        else:
            core = piece
        item = f"{prefix}{core}{suffix}"
        if idx < total - 1:
            item += connector
        wrapped.append(item)
    return pd.DataFrame({"结果": wrapped})


# ---------------------------------------------------------------------------
# 异常值与标准化
# ---------------------------------------------------------------------------

def handle_outliers(df: pd.DataFrame, column: str, action: str) -> pd.DataFrame:
    """异常值处理（基于IQR）。

    action: mark（新增异常标记列）、replace_median（以非异常中位数替换）、
            clip（截断到IQR边界）、remove（删除异常行）。
    """
    _check_column(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}")

    mask = outlier_mask(df, column)
    num = _to_numeric(df[column])
    out = df.copy()

    if action == "mark":
        out[f"{column}_异常标记"] = mask.to_numpy()
    elif action == "remove":
        out = out.loc[~mask.to_numpy()].reset_index(drop=True)
    elif action == "replace_median":
        normal = num[~mask]
        median = normal.median()
        out[column] = num.where(~mask, median)
    else:
        lower, upper = iqr_bounds(num)
        out[column] = num.clip(lower, upper)
    return out


def zscore_normalize(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Z-score标准化，新增 “字段_zscore” 列。标准差为0时结果全部为0。"""
    _check_column(df, column)
    num = _to_numeric(df[column])
    mean = num.mean()
    std = num.std()
    out = df.copy()
    if pd.isna(std) or std == 0:
        out[f"{column}_zscore"] = 0.0
    else:
        out[f"{column}_zscore"] = ((num - mean) / std).round(4)
    return out


# ---------------------------------------------------------------------------
# 格式化规则应用
# ---------------------------------------------------------------------------

def apply_rules(df: pd.DataFrame, rules: list[dict] | None) -> pd.DataFrame:
    """依次应用格式化规则。规则引用的字段不存在时跳过。

    规则格式示例：
      {"op": "mapping", "column": c, "mapping": {...}}
      {"op": "numeric", "column": c, "mode": "decimal", "decimals": 2}
      {"op": "date", "column": c, "fmt": "%Y-%m-%d"}
      {"op": "string", "column": c, "mode": "upper"}
      {"op": "fill", "column": c, "method": "mean"}
    """
    out = df
    for rule in rules or []:
        column = rule.get("column")
        if column is not None and column not in out.columns:
            continue
        op = rule.get("op")
        if op == "mapping":
            out = replace_by_mapping(out, column, rule["mapping"])
        elif op == "numeric":
            out = format_numeric(out, column, rule.get("mode", "decimal"), rule.get("decimals", 2))
        elif op == "date":
            out = standardize_dates(out, column, rule.get("fmt", "%Y-%m-%d"))
        elif op == "string":
            out = process_strings(out, column, rule["mode"])
        elif op == "fill":
            out = handle_missing_values_fill(out, column, rule["method"])
        else:
            raise ValueError(f"未知的格式化规则：{op}")
    return out

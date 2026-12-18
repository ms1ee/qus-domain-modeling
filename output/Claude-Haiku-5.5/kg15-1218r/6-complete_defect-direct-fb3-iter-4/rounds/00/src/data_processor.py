"""数据格式操作与数据清洗（缺失值处理）模块。"""

import os
import re
import warnings
from typing import Dict, Iterable, List, Optional

import numpy as np
import pandas as pd

from src.utils import infer_column_type

QUOTE_MODES = {"none": "不加标记", "single": "单引号 '", "double": "双引号 \""}
STRING_MODES = {
    "upper": "转换为大写",
    "lower": "转换为小写",
    "title": "首字母大写",
    "strip": "去除首尾空格并压缩中间空格",
    "remove_spaces": "去除所有空格",
    "remove_special": "过滤特殊字符（保留字母、数字、汉字、下划线）",
}
DATE_FORMAT_OPTIONS = [
    ("%Y-%m-%d", "2024-01-31 格式 (%Y-%m-%d)"),
    ("%Y/%m/%d", "2024/01/31 格式 (%Y/%m/%d)"),
    ("%Y年%m月%d日", "2024年01月31日 格式 (%Y年%m月%d日)"),
    ("%d/%m/%Y", "31/01/2024 格式 (%d/%m/%Y)"),
    ("%Y%m%d", "20240131 格式 (%Y%m%d)"),
]
FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill", "drop")


def _check_columns(df: pd.DataFrame, columns: Iterable[str]) -> None:
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"字段不存在: {', '.join(str(m) for m in missing)}")


def _to_text(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


# ---------------------------------------------------------------- 行列转换

def row_to_column(df: pd.DataFrame, key_column: str, value_column: str,
                  delimiter: str = ",", connector: str = "",
                  prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """行转列：按聚合键分组，将值字段合并为一个字符串。

    每个值格式化为 prefix + 值 + suffix；值之间的分隔为 delimiter + connector。
    返回包含 [聚合键, 合并结果] 两列的 DataFrame。
    """
    _check_columns(df, [key_column, value_column])
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    work = df[[key_column, value_column]].dropna(subset=[key_column])
    joiner = delimiter + connector
    rows = []
    for key, group in work.groupby(key_column, sort=False):
        items = [f"{prefix}{_to_text(v)}{suffix}" for v in group[value_column] if pd.notna(v)]
        rows.append({key_column: key, "合并结果": joiner.join(items)})
    return pd.DataFrame(rows, columns=[key_column, "合并结果"])


def column_to_row(df: pd.DataFrame, id_columns: List[str], value_columns: List[str]) -> pd.DataFrame:
    """列转行：将多个值字段展开为“字段/值”的长表格式。"""
    if not value_columns:
        raise ValueError("请至少选择一个需要转换为行的值字段。")
    _check_columns(df, list(id_columns) + list(value_columns))
    return df.melt(id_vars=list(id_columns) or None,
                   value_vars=list(value_columns),
                   var_name="字段", value_name="值")


def _mark(value, mode: str) -> str:
    text = "" if pd.isna(value) else _to_text(value)
    if mode == "single":
        return "'" + text.replace("'", "''") + "'"
    if mode == "double":
        return '"' + text.replace('"', '""') + '"'
    return text


def row_by_row_text(df: pd.DataFrame, columns: List[str], delimiter: str = ",",
                    connector: str = "", prefix: str = "", suffix: str = "",
                    quote_mode: str = "none") -> pd.DataFrame:
    """行模式：逐行将所选字段拼接为文本，可选单引号/双引号标记。"""
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记方式: {quote_mode}")
    if not columns:
        raise ValueError("请至少选择一个字段。")
    _check_columns(df, columns)
    joiner = delimiter + connector
    texts = []
    for _, row in df[columns].iterrows():
        items = [prefix + _mark(row[c], quote_mode) + suffix for c in columns]
        texts.append(joiner.join(items))
    return pd.DataFrame({"行号": list(range(1, len(df) + 1)), "行文本": texts})


# ---------------------------------------------------------------- 格式化

def load_mapping_file(path: str) -> Dict[str, str]:
    """读取映射表：首行为表头，第一列为原值，第二列为新值。"""
    if not os.path.isfile(path):
        raise ValueError("映射文件不存在，请检查路径。")
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        elif ext in (".xlsx", ".xls"):
            table = pd.read_excel(path, dtype=str)
        else:
            raise ValueError("映射文件仅支持 .xlsx、.xls 或 .csv 格式。")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"映射文件读取失败: {exc}") from exc
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（第一列原值，第二列新值）。")
    mapping: Dict[str, str] = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new)
    if not mapping:
        raise ValueError("映射文件中没有有效的映射规则。")
    return mapping


def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """枚举值替换：未在映射表中的值保持不变。"""
    _check_columns(df, [column])
    result = df.copy()

    def _replace(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value), value)

    result[column] = result[column].map(_replace)
    return result


def format_numeric(df: pd.DataFrame, column: str, decimals: int = 2, mode: str = "fixed") -> pd.DataFrame:
    """数值格式化：fixed（固定小数位）/ percent（百分比）/ scientific（科学计数法）。"""
    _check_columns(df, [column])
    if decimals < 0:
        raise ValueError("小数位数不能为负数。")
    result = df.copy()
    numeric = pd.to_numeric(result[column], errors="coerce")
    if mode == "fixed":
        result[column] = numeric.round(decimals)
    elif mode == "percent":
        result[column] = numeric.map(
            lambda v: f"{v * 100:.{decimals}f}%" if pd.notna(v) else None)
    elif mode == "scientific":
        result[column] = numeric.map(
            lambda v: f"{v:.{decimals}e}" if pd.notna(v) else None)
    else:
        raise ValueError(f"不支持的数值格式化方式: {mode}")
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "%Y-%m-%d") -> pd.DataFrame:
    """日期标准化：无法解析的原始值保持不变。"""
    _check_columns(df, [column])
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    result[column] = formatted.where(parsed.notna(), result[column])
    return result


def _transform_string(text: str, mode: str) -> str:
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "strip":
        return re.sub(r"\s+", " ", text).strip()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", text)
    if mode == "remove_special":
        return re.sub(r"[^\w]", "", text)
    raise ValueError(f"不支持的字符串处理方式: {mode}")


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、空格处理、特殊字符过滤。"""
    _check_columns(df, [column])
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式: {mode}")
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else _transform_string(str(v), mode))
    return result


def apply_format_config(df: pd.DataFrame, config: List[dict]) -> pd.DataFrame:
    """按已配置的格式化规则依次处理数据（用于导出时应用格式）。"""
    result = df.copy()
    for rule in config:
        column = rule.get("column")
        if column not in result.columns:
            continue
        op = rule.get("op")
        if op == "enum":
            result = replace_enum_values(result, column, rule["mapping"])
        elif op == "numeric":
            result = format_numeric(result, column, rule.get("decimals", 2), rule.get("mode", "fixed"))
        elif op == "date":
            result = standardize_dates(result, column, rule.get("format", "%Y-%m-%d"))
        elif op == "string":
            result = process_strings(result, column, rule.get("mode", "strip"))
    return result


# ---------------------------------------------------------------- 缺失值

def missing_by_field(df: pd.DataFrame) -> pd.DataFrame:
    """按字段统计缺失数量与缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        cnt = int(df[col].isna().sum())
        rows.append({"字段名": col, "缺失数": cnt,
                     "缺失比例": round(cnt / total, 4) if total else 0.0})
    return pd.DataFrame(rows, columns=["字段名", "缺失数", "缺失比例"])


def missing_by_record(df: pd.DataFrame) -> pd.DataFrame:
    """按记录统计缺失情况，仅返回存在缺失值的记录。"""
    miss = df.isna().sum(axis=1).to_numpy()
    pos = np.flatnonzero(miss > 0)
    n_cols = max(df.shape[1], 1)
    return pd.DataFrame({
        "行号": pos + 1,
        "缺失字段数": miss[pos].astype(int),
        "缺失比例": np.round(miss[pos] / n_cols, 4),
    }, columns=["行号", "缺失字段数", "缺失比例"])


def drop_missing_rows(df: pd.DataFrame, columns: Optional[List[str]] = None,
                      how: str = "any") -> pd.DataFrame:
    """删除含缺失值的记录，可指定判断字段。"""
    if how not in ("any", "all"):
        raise ValueError("删除方式只能为 any 或 all。")
    if columns:
        _check_columns(df, columns)
    return df.dropna(subset=columns or None, how=how).reset_index(drop=True)


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """处理指定字段的缺失值。

    method 可选：
      mean   - 均值填充（数值型）
      median - 中位数填充（数值型）
      mode   - 众数填充
      zero   - 填充为 0
      ffill  - 前向填充
      bfill  - 后向填充
      drop   - 删除该字段缺失的记录
    返回处理后的 DataFrame。
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的缺失值处理方法: {method}")
    result = df.copy()
    series = result[column]

    if method == "drop":
        return result.dropna(subset=[column]).reset_index(drop=True)
    if method == "ffill":
        filled = series.ffill()
    elif method == "bfill":
        filled = series.bfill()
    elif method == "zero":
        filled = series.fillna(0)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            return result
        filled = series.fillna(modes.iloc[0])
    else:
        if infer_column_type(series) != "numerical":
            raise ValueError(f"字段 {column} 不是数值型字段，不能使用 {method} 填充。")
        numeric = pd.to_numeric(series, errors="coerce")
        value = numeric.mean() if method == "mean" else numeric.median()
        if pd.isna(value):
            return result
        filled = numeric.fillna(value)
    result[column] = filled
    return result

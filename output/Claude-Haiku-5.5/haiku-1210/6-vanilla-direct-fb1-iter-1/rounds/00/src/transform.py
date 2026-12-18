"""数据格式操作：行列转换、枚举值替换、数值/日期/字符串格式化。"""

import os
import re
import warnings
from typing import Any, List, Optional, Tuple

import numpy as np
import pandas as pd

from src.analysis import require_column

DELIMITER_CHOICES: List[Tuple[str, Optional[str]]] = [
    ("自动识别", None),
    ("逗号 (,)", ","),
    ("中文逗号 (，)", "，"),
    ("分号 (;)", ";"),
    ("中文分号 (；)", "；"),
    ("制表符 (Tab)", "\t"),
    ("空格 ( )", " "),
]
_AUTO_CANDIDATES = [",", ";", "，", "；", "\t", " "]

MARKING_CHOICES: List[Tuple[str, str]] = [
    ("无标记", "none"),
    ("单引号 (')", "single"),
    ("双引号 (\")", "double"),
]

DATE_FORMAT_CHOICES: List[Tuple[str, str]] = [
    ("ISO 8601 日期 (YYYY-MM-DD)", "%Y-%m-%d"),
    ("ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)", "%Y-%m-%dT%H:%M:%S"),
    ("斜线格式 (YYYY/MM/DD)", "%Y/%m/%d"),
    ("中文格式 (YYYY年MM月DD日)", "%Y年%m月%d日"),
    ("紧凑格式 (YYYYMMDD)", "%Y%m%d"),
]

NUMERIC_FORMAT_CHOICES: List[Tuple[str, str]] = [
    ("固定小数位", "fixed"),
    ("百分比", "percent"),
    ("科学计数法", "scientific"),
]

STRING_MODE_CHOICES: List[Tuple[str, str]] = [
    ("转大写", "upper"),
    ("转小写", "lower"),
    ("首字母大写", "title"),
    ("去除首尾及多余空格", "strip"),
    ("去除所有空格", "remove_spaces"),
    ("过滤特殊字符（保留字母、数字、汉字）", "filter_special"),
]


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return False
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def detect_delimiter(series: pd.Series) -> Optional[str]:
    """自动识别字段中最常见的分隔符（逗号/分号/空格/Tab 等），无法识别时返回 None。"""
    texts = [str(v) for v in series.dropna()]
    best, best_count = None, 0
    for cand in _AUTO_CANDIDATES:
        count = sum(t.count(cand) for t in texts)
        if count > best_count:
            best, best_count = cand, count
    return best


def split_items(text: str, delimiter: Optional[str]) -> List[str]:
    if delimiter is None:
        stripped = text.strip()
        return [stripped] if stripped else []
    if delimiter.isspace():
        parts = text.split()
    else:
        parts = re.split(re.escape(delimiter), text)
    return [p.strip() for p in parts if p.strip()]


def apply_text_marking(item: str, mode: str) -> str:
    if mode == "none":
        return item
    if mode == "single":
        return f"'{item}'"
    if mode == "double":
        return f'"{item}"'
    raise ValueError("文本标记方式仅支持 none、single 或 double。")


def _decorate(value: str, prefix: str, suffix: str) -> str:
    return f"{prefix}{value}{suffix}"


def row_to_column(df: pd.DataFrame, key_column: str, value_column: str,
                  mode: str = "join", connector: str = ",",
                  prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """行转列：按聚合键分组。mode='join' 用连接符合并为单元格；mode='expand' 展开为多列。"""
    require_column(df, key_column)
    require_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    if mode not in ("join", "expand"):
        raise ValueError("行转列模式仅支持 join 或 expand。")
    records = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        values = [_decorate(str(v), prefix, suffix)
                  for v in group[value_column] if not _is_missing(v)]
        if mode == "join":
            records.append({key_column: key, f"{value_column}_合并": connector.join(values)})
        else:
            row = {key_column: key}
            for i, v in enumerate(values, 1):
                row[f"{value_column}_{i}"] = v
            records.append(row)
    if mode == "join":
        return pd.DataFrame(records, columns=[key_column, f"{value_column}_合并"])
    return pd.DataFrame(records)


def column_to_row(df: pd.DataFrame, column: str, delimiter: Optional[str] = None,
                  prefix: str = "", suffix: str = "", marking: str = "none") -> pd.DataFrame:
    """列转行：按分隔符将单元格拆分为多行，其余字段保持复制。delimiter 为 None 时自动识别。"""
    require_column(df, column)
    delim = delimiter if delimiter is not None else detect_delimiter(df[column])
    rows = []
    for record in df.to_dict(orient="records"):
        cell = record[column]
        if _is_missing(cell):
            items: List[Optional[str]] = [None]
        else:
            parts = split_items(str(cell), delim)
            items = list(parts) if parts else [None]
        for item in items:
            new_row = dict(record)
            if item is None:
                new_row[column] = None
            else:
                new_row[column] = _decorate(apply_text_marking(item, marking), prefix, suffix)
            rows.append(new_row)
    return pd.DataFrame(rows, columns=list(df.columns))


def _map_value(value: Any, mapping: dict) -> Any:
    if _is_missing(value):
        return value
    return mapping.get(str(value).strip(), value)


def load_mapping(path: str) -> dict:
    """读取枚举映射表（第一列为原值，第二列为新值，首行为表头）。"""
    path = path.strip().strip('"').strip("'")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        try:
            table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        except UnicodeDecodeError:
            table = pd.read_csv(path, dtype=str, encoding="gbk")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 .csv、.xlsx 或 .xls 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列：原值列与新值列。")
    mapping = {}
    for orig, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if _is_missing(orig) or _is_missing(new):
            continue
        mapping[str(orig).strip()] = str(new)
    if not mapping:
        raise ValueError("映射文件中没有有效的映射关系。")
    return mapping


def replace_enum(df: pd.DataFrame, columns: List[str], mapping: dict) -> pd.DataFrame:
    """枚举值替换：将字段中的原值按映射表替换为新值。"""
    result = df.copy()
    for col in columns:
        require_column(result, col)
        result[col] = result[col].map(lambda v: _map_value(v, mapping))
    return result


def _to_numeric_strict(series: pd.Series, column: str) -> pd.Series:
    converted = pd.to_numeric(series, errors="coerce")
    bad = converted.isna() & series.notna()
    if bad.any():
        raise ValueError(f"字段 '{column}' 中存在无法识别为数字的值。")
    return converted


def format_numeric(df: pd.DataFrame, columns: List[str], decimals: int = 2,
                   mode: str = "fixed") -> pd.DataFrame:
    """数值格式化：固定小数位（数值）、百分比（文本）、科学计数法（文本）。"""
    if mode not in ("fixed", "percent", "scientific"):
        raise ValueError("数值格式化方式仅支持 fixed、percent 或 scientific。")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数。")
    result = df.copy()
    for col in columns:
        require_column(result, col)
        values = _to_numeric_strict(result[col], col)
        if mode == "fixed":
            result[col] = values.round(decimals)
        elif mode == "percent":
            result[col] = values.map(
                lambda v, d=decimals: np.nan if pd.isna(v) else f"{v * 100:.{d}f}%")
        else:
            result[col] = values.map(
                lambda v, d=decimals: np.nan if pd.isna(v) else f"{v:.{d}e}")
    return result


def standardize_dates(df: pd.DataFrame, columns: List[str],
                      output_format: str = "%Y-%m-%d") -> pd.DataFrame:
    """日期标准化：解析后按指定格式输出；无法解析的值保持原样。"""
    result = df.copy()
    for col in columns:
        require_column(result, col)
        original = result[col]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(original, errors="coerce")
        formatted = parsed.dt.strftime(output_format)
        result[col] = formatted.where(parsed.notna(), original)
    return result


_STRING_FUNCS = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "title": lambda s: s.title(),
    "strip": lambda s: re.sub(r"\s+", " ", s).strip(),
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "filter_special": lambda s: re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", s),
}


def process_strings(df: pd.DataFrame, columns: List[str], mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、空格处理、特殊字符过滤。"""
    if mode not in _STRING_FUNCS:
        raise ValueError("字符串处理方式不受支持。")
    func = _STRING_FUNCS[mode]
    result = df.copy()
    for col in columns:
        require_column(result, col)
        result[col] = result[col].map(lambda v: v if _is_missing(v) else func(str(v)))
    return result

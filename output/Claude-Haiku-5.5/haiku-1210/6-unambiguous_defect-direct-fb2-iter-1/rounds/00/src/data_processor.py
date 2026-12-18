"""数据格式操作与数据内容清洗模块。

包含：行列转换、枚举值替换、数值格式化、日期标准化、字符串处理、
缺失值统计与处理、Z-score 标准化、异常值处理，以及格式化规则的统一应用。
"""
from __future__ import annotations

import os
import re
import warnings
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from analysis import ensure_numeric, iqr_bounds

DELIMITER_OPTIONS: List[Tuple[Optional[str], str]] = [
    (None, "自动识别"),
    (",", "逗号(,)"),
    (";", "分号(;)"),
    (" ", "空格"),
    ("\t", "制表符(Tab)"),
]
AUTO_DELIMITER_CANDIDATES = [",", ";", " ", "\t"]

QUOTE_MODES: Dict[str, str] = {
    "none": "不加引号",
    "double_if_needed": "按需加双引号（内容含分隔符或引号时）",
    "double": "全部加双引号",
    "single": "全部加单引号",
}

FILL_METHODS: Dict[str, str] = {
    "mean": "均值填充（仅数值型）",
    "median": "中位数填充（仅数值型）",
    "mode": "众数填充",
    "ffill": "前向填充",
    "bfill": "后向填充",
    "zero": "填充为 0",
    "unknown": "填充为「未知」",
}

STRING_MODES: Dict[str, str] = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "strip": "去除首尾空格",
    "remove_spaces": "去除所有空白字符",
    "filter_special": "过滤特殊字符（保留字母、数字、汉字）",
}

OUTLIER_ACTIONS: Dict[str, str] = {
    "mark": "仅标记异常（新增标记列）",
    "clip": "截断至IQR边界",
    "median": "替换为中位数",
    "remove": "删除异常记录",
}


def _require_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段「{column}」不存在。")


def _to_python(value: Any) -> Any:
    """将numpy标量转换为Python原生类型，便于JSON序列化。"""
    if isinstance(value, np.generic):
        return value.item()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _key_text(value: Any) -> str:
    """生成用于映射比较的文本键（1.0 与 1 视为相同）。"""
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


# ---------------------------------------------------------------- 行列转换

def detect_delimiter_column(series: pd.Series) -> str:
    """统计字段中各候选分隔符出现次数，返回出现最多的分隔符（默认逗号）。"""
    counts = {delimiter: 0 for delimiter in AUTO_DELIMITER_CANDIDATES}
    for value in series.dropna().astype(str):
        for delimiter in counts:
            counts[delimiter] += value.count(delimiter)
    best = max(counts, key=lambda d: counts[d])
    return best if counts[best] > 0 else ","


def _quote(value: str, mode: str, delimiter: str) -> str:
    """按文本标记模式为值添加引号。"""
    if mode == "none":
        return value
    if mode == "double":
        return '"' + value.replace('"', '""') + '"'
    if mode == "single":
        return "'" + value.replace("'", "''") + "'"
    if mode == "double_if_needed":
        if delimiter in value or '"' in value:
            return '"' + value.replace('"', '""') + '"'
        return value
    raise ValueError(f"不支持的文本标记模式：{mode}")


def split_column_to_rows(df: pd.DataFrame, column: str, delimiter: Optional[str] = None,
                         prefix: str = "", suffix: str = "", quote_mode: str = "none") -> pd.DataFrame:
    """列转行（行拆分）：按分隔符将单元格拆分为多行。delimiter 为 None 时自动识别。"""
    _require_column(df, column)
    if quote_mode not in QUOTE_MODES:
        raise ValueError("不支持的文本标记模式。")
    delim = delimiter if delimiter else detect_delimiter_column(df[column])

    def _split(value: Any) -> List[Any]:
        if pd.isna(value):
            return [np.nan]
        parts = [part.strip() for part in str(value).split(delim)]
        parts = [part for part in parts if part]
        if not parts:
            return [np.nan]
        return [f"{prefix}{_quote(part, quote_mode, delim)}{suffix}" for part in parts]

    result = df.copy()
    result[column] = result[column].apply(_split)
    return result.explode(column, ignore_index=True)


def rows_to_column(df: pd.DataFrame, key_columns: Sequence[str], value_column: str,
                   pivot_column: Optional[str] = None, connector: str = ",",
                   prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """行转列：按聚合键汇总值字段。

    - 指定 pivot_column 时，以透视列的取值作为新列（每个键一行）。
    - 未指定时，同一聚合键下的值使用 connector 连接为一个单元格。
    prefix / suffix 会添加到每个值（或透视列名）的前后。
    """
    if not key_columns:
        raise ValueError("请至少指定一个聚合键字段。")
    for column in list(key_columns) + [value_column] + ([pivot_column] if pivot_column else []):
        _require_column(df, column)
    if value_column in key_columns:
        raise ValueError("值字段不能同时作为聚合键字段。")

    if pivot_column:
        wide = df.pivot_table(index=list(key_columns), columns=pivot_column,
                              values=value_column, aggfunc="first")
        wide.columns = [f"{prefix}{col}{suffix}" for col in wide.columns]
        wide = wide.reset_index()
        wide.columns.name = None
        return wide

    def _join(values: pd.Series) -> Any:
        items = [str(v) for v in values if not pd.isna(v)]
        if not items:
            return np.nan
        return prefix + connector.join(items) + suffix

    grouped = df.groupby(list(key_columns), dropna=False, sort=False)[value_column].agg(_join)
    return grouped.reset_index()


# ---------------------------------------------------------------- 格式化

def replace_enum(df: pd.DataFrame, column: str, mapping: Dict[str, Any]) -> pd.DataFrame:
    """枚举值替换：根据映射表替换字段取值，未匹配的值保持不变。"""
    _require_column(df, column)
    lookup = {_key_text(key): _to_python(value) for key, value in mapping.items()}
    result = df.copy()

    def _replace(value: Any) -> Any:
        if pd.isna(value):
            return value
        return lookup.get(_key_text(value), value)

    result[column] = result[column].map(_replace)
    return result


def parse_mapping_text(text: str) -> Dict[str, Any]:
    """解析手动输入的映射关系，格式：原值=新值;原值=新值。"""
    mapping: Dict[str, Any] = {}
    for segment in re.split(r"[;；\n]", text):
        segment = segment.strip()
        if not segment:
            continue
        if "=" not in segment:
            raise ValueError(f"映射格式错误：「{segment}」，应为 原值=新值。")
        old, new = segment.split("=", 1)
        old = old.strip()
        if not old:
            raise ValueError("映射中的原值不能为空。")
        mapping[old] = new.strip()
    return mapping


def load_mapping_file(path: str) -> Dict[str, Any]:
    """读取映射文件（.xlsx/.xls/.csv），前两列分别为原值与新值。"""
    abs_path = os.path.abspath(os.path.expanduser(path.strip()))
    if not os.path.isfile(abs_path):
        raise ValueError(f"映射文件不存在：{abs_path}")
    ext = os.path.splitext(abs_path)[1].lower()
    if ext in (".xlsx", ".xls"):
        table = pd.read_excel(abs_path)
    elif ext == ".csv":
        table = pd.read_csv(abs_path, encoding="utf-8-sig")
    else:
        raise ValueError("映射文件仅支持 .xlsx、.xls 或 .csv 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列：第一列为原值，第二列为新值。")
    mapping: Dict[str, Any] = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[_key_text(old)] = "" if pd.isna(new) else _to_python(new)
    if not mapping:
        raise ValueError("映射文件中没有有效的映射关系。")
    return mapping


def format_numeric(df: pd.DataFrame, column: str, decimals: int = 2, mode: str = "fixed") -> pd.DataFrame:
    """数值格式化：mode 可选 fixed(固定小数位)、percent(百分比)、scientific(科学计数法)。"""
    if not isinstance(decimals, int) or not 0 <= decimals <= 10:
        raise ValueError("小数位数应为 0 至 10 之间的整数。")
    if mode not in ("fixed", "percent", "scientific"):
        raise ValueError("数值格式化模式仅支持 fixed、percent、scientific。")
    values = ensure_numeric(df, column)
    result = df.copy()
    if mode == "fixed":
        result[column] = values.round(decimals)
    elif mode == "percent":
        result[column] = values.map(
            lambda x: np.nan if pd.isna(x) else f"{x * 100:.{decimals}f}%")
    else:
        result[column] = values.map(
            lambda x: np.nan if pd.isna(x) else f"{x:.{decimals}e}")
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "%Y-%m-%d") -> pd.DataFrame:
    """日期标准化：统一输出为指定格式（默认 ISO 8601），无法解析的保持原样。"""
    _require_column(df, column)
    try:
        pd.Timestamp(2000, 1, 2).strftime(date_format)
    except ValueError as exc:
        raise ValueError(f"日期格式不合法：{exc}") from exc
    series = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), series.astype(object))
    return result


_STRING_FUNCS: Dict[str, Callable[[str], str]] = {
    "upper": lambda t: t.upper(),
    "lower": lambda t: t.lower(),
    "title": lambda t: t.title(),
    "strip": lambda t: t.strip(),
    "remove_spaces": lambda t: re.sub(r"\s+", "", t),
    "filter_special": lambda t: re.sub(r"[^0-9A-Za-z\u4e00-\u9fa5]", "", t),
}


def process_string(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、去空格、特殊字符过滤。"""
    _require_column(df, column)
    if mode not in _STRING_FUNCS:
        raise ValueError("字符串处理模式不合法。")
    func = _STRING_FUNCS[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


def describe_rule(rule: Dict[str, Any]) -> str:
    """生成格式化规则的可读描述。"""
    op = rule.get("op")
    column = rule.get("column")
    if op == "enum":
        return f"枚举替换[{column}] 映射{len(rule.get('mapping', {}))}项"
    if op == "numeric":
        return f"数值格式化[{column}] 小数位{rule.get('decimals')} 模式{rule.get('mode')}"
    if op == "date":
        return f"日期标准化[{column}] 格式{rule.get('fmt')}"
    if op == "string":
        return f"字符串处理[{column}] {STRING_MODES.get(rule.get('mode'), rule.get('mode'))}"
    return str(rule)


def apply_format_rules(df: pd.DataFrame, rules: Sequence[Dict[str, Any]]) -> pd.DataFrame:
    """按顺序应用已配置的格式化规则；字段不存在的规则会被跳过。"""
    result = df.copy()
    for rule in rules:
        column = rule.get("column")
        if column not in result.columns:
            continue
        op = rule.get("op")
        if op == "enum":
            result = replace_enum(result, column, rule["mapping"])
        elif op == "numeric":
            result = format_numeric(result, column, rule.get("decimals", 2), rule.get("mode", "fixed"))
        elif op == "date":
            result = standardize_dates(result, column, rule["fmt"])
        elif op == "string":
            result = process_string(result, column, rule["mode"])
        else:
            raise ValueError(f"未知的格式化规则：{op}")
    return result


# ---------------------------------------------------------------- 缺失值

def missing_statistics(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """缺失值统计：返回 (按字段统计表, 按记录统计表)。"""
    total = len(df)
    field_rows = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        field_rows.append({
            "字段名": str(column),
            "缺失数": missing,
            "缺失比例": missing / total if total else 0.0,
        })
    field_table = pd.DataFrame(field_rows, columns=["字段名", "缺失数", "缺失比例"])

    per_row = df.isna().sum(axis=1)
    distribution = per_row.value_counts().sort_index()
    record_rows = []
    for missing_fields, count in zip(distribution.index, distribution.values):
        count = int(count)
        record_rows.append({
            "缺失字段数": int(missing_fields),
            "记录数": count,
            "占比": count / total if total else 0.0,
        })
    record_table = pd.DataFrame(record_rows, columns=["缺失字段数", "记录数", "占比"])
    return field_table, record_table


def drop_missing(df: pd.DataFrame, columns: Optional[Sequence[str]] = None, how: str = "any") -> pd.DataFrame:
    """删除缺失记录。how=any：任一指定字段缺失即删除；how=all：全部缺失才删除。"""
    if how not in ("any", "all"):
        raise ValueError("删除条件仅支持 any 或 all。")
    if columns:
        for column in columns:
            _require_column(df, column)
    return df.dropna(subset=list(columns) if columns else None, how=how).reset_index(drop=True)


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """缺失值填充。method 取值见 FILL_METHODS：mean/median/mode/ffill/bfill/zero/unknown。"""
    _require_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median"):
        numeric = ensure_numeric(result, column)
        if numeric.dropna().empty:
            raise ValueError(f"字段「{column}」没有有效数值，无法计算填充值。")
        fill_value = numeric.mean() if method == "mean" else numeric.median()
        filled = numeric.fillna(fill_value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError(f"字段「{column}」没有有效取值，无法计算众数。")
        filled = series.fillna(modes.iloc[0])
    elif method == "ffill":
        filled = series.ffill()
    elif method == "bfill":
        filled = series.bfill()
    elif method == "zero":
        filled = series.fillna(0)
    else:
        filled = series.fillna("未知")
    result[column] = filled
    return result


# ---------------------------------------------------------------- 异常值与标准化

def zscore_normalize(df: pd.DataFrame, column: str, threshold: float = 3.0) -> pd.DataFrame:
    """Z-score 标准化：新增 Z 分数列与异常标记列（|Z| > threshold 视为异常）。"""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    values = ensure_numeric(df, column)
    valid = values.dropna()
    if valid.empty:
        raise ValueError(f"字段「{column}」没有有效数值，无法计算 Z-score。")
    mean = valid.mean()
    std = valid.std(ddof=0)
    if pd.notna(std) and std > 0:
        z_scores = (values - mean) / std
    else:
        z_scores = pd.Series(0.0, index=values.index)
    z_scores = z_scores.where(values.notna())
    result = df.copy()
    result[f"{column}_Z分数"] = z_scores.round(4)
    result[f"{column}_Z异常"] = (z_scores.abs() > threshold).fillna(False).astype(bool)
    return result


def handle_outliers(df: pd.DataFrame, column: str, action: str = "mark") -> pd.DataFrame:
    """基于 IQR 的异常值处理。action 取值见 OUTLIER_ACTIONS。"""
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}")
    values = ensure_numeric(df, column)
    if values.dropna().empty:
        raise ValueError(f"字段「{column}」没有有效数值，无法进行异常值处理。")
    _, _, lower, upper = iqr_bounds(values)
    is_outlier = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    result = df.copy()
    if action == "mark":
        result[f"{column}_异常标记"] = is_outlier
    elif action == "clip":
        result[column] = values.clip(lower, upper)
    elif action == "median":
        result[column] = values.mask(is_outlier, values.median())
    else:
        result = result[~is_outlier].reset_index(drop=True)
    return result

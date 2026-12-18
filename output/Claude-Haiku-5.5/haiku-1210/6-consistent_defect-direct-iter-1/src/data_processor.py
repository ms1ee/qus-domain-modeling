"""数据格式操作（行列转换、枚举替换、数值/日期/字符串格式化）与数据内容清洗。"""

import re

import numpy as np
import pandas as pd

from analysis import is_numeric_series, iqr_bounds
from data_io import parse_dates

QUOTE_MARKS = {"none": "", "single": "'", "double": '"'}
NUMERIC_MODES = ("decimal", "percent", "scientific")
NUMERIC_LABELS = {"decimal": "小数位保留", "percent": "百分比", "scientific": "科学计数法"}
STRING_MODES = ("upper", "lower", "title", "nospace", "filter")
STRING_LABELS = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "nospace": "去除所有空格",
    "filter": "过滤特殊字符",
}
OUTLIER_ACTIONS = ("mark", "clip", "median", "remove")
FILL_METHODS = ("mean", "median", "mode")
MAX_DECIMALS = 10
ISO_DATE_FORMAT = "%Y-%m-%d"
ISO_DATETIME_FORMAT = "%Y-%m-%dT%H:%M:%S"

_SPECIAL_CHARS = re.compile(r"[^\w\s]")
_WHITESPACE = re.compile(r"\s+")


def _check_columns(df, columns):
    missing = [str(c) for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"字段不存在：{'、'.join(missing)}")


def _check_numeric_column(df, column):
    _check_columns(df, [column])
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


def _is_missing(value):
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------- 行列转换

def row_to_column(df, key_col, value_col, join_values=False, delimiter=",",
                  prefix="", suffix="", connector="_"):
    """
    行转列。
    join_values=False：按键分组，同一键的多个值依次展开为多列（宽表）。
    join_values=True：同一键的多个值用 delimiter 合并为单个单元格（聚合）。
    """
    _check_columns(df, [key_col, value_col])
    if key_col == value_col:
        raise ValueError("聚合键字段与值字段不能相同。")
    work = df[[key_col, value_col]].copy()

    if join_values:
        grouped = work.groupby(key_col, sort=False)[value_col].apply(
            lambda s: delimiter.join(s.astype(str))
        )
        result = grouped.reset_index()
        result.columns = [key_col, f"{prefix}{value_col}{suffix}"]
        return result

    work["_seq"] = work.groupby(key_col, sort=False).cumcount() + 1
    wide = work.pivot(index=key_col, columns="_seq", values=value_col)
    wide.columns = [f"{prefix}{value_col}{connector}{int(c)}{suffix}" for c in wide.columns]
    return wide.reset_index()


def column_to_row(df, columns, connector="", prefix="", suffix="", mark="none"):
    """
    列转行（逐行模式）。每行的所选字段按英文逗号连接成一个字符串。
    connector 紧接在逗号之后追加；prefix/suffix 加在每行首尾；
    mark 为 none / single（单引号）/ double（双引号）。
    """
    if not columns:
        raise ValueError("请至少选择一个字段。")
    _check_columns(df, columns)
    if mark not in QUOTE_MARKS:
        raise ValueError("文本标记方式无效。")
    quote = QUOTE_MARKS[mark]
    separator = "," + connector
    rows = []
    for values in df[list(columns)].itertuples(index=False, name=None):
        items = []
        for value in values:
            text = "" if _is_missing(value) else str(value)
            items.append(f"{quote}{text}{quote}")
        rows.append(f"{prefix}{separator.join(items)}{suffix}")
    return pd.DataFrame({"combined": rows})


# ---------------------------------------------------------------- 格式化

def parse_mapping_text(text):
    """解析 '原值=新值;原值2=新值2' 格式的映射文本。"""
    mapping = {}
    for part in re.split(r"[;；]", text or ""):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射项格式错误：'{part}'，应为 原值=新值")
        key, value = part.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError("原值不能为空。")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("映射规则不能为空。")
    return mapping


def replace_enum(df, column, mapping):
    """枚举值替换：将字段中等于原值的取值替换为新值。"""
    _check_columns(df, [column])
    out = df.copy()
    out[column] = out[column].map(
        lambda v: mapping.get(str(v), v) if not _is_missing(v) else v
    )
    return out


def format_numeric(df, column, decimals, mode="decimal"):
    """数值格式化：小数位保留 / 百分比字符串 / 科学计数法字符串。"""
    _check_numeric_column(df, column)
    if mode not in NUMERIC_MODES:
        raise ValueError("数值格式化方式无效。")
    if not isinstance(decimals, int) or not 0 <= decimals <= MAX_DECIMALS:
        raise ValueError(f"小数位数必须为 0 至 {MAX_DECIMALS} 之间的整数。")
    out = df.copy()
    series = out[column]
    if mode == "decimal":
        out[column] = series.round(decimals)
        return out

    def convert(value):
        if _is_missing(value):
            return value
        if mode == "percent":
            return f"{float(value) * 100:.{decimals}f}%"
        return f"{float(value):.{decimals}e}"

    out[column] = series.map(convert)
    return out


def standardize_dates(df, column, with_time=False):
    """日期标准化，输出 ISO 8601 格式（日期或日期时间）。"""
    _check_columns(df, [column])
    fmt = ISO_DATETIME_FORMAT if with_time else ISO_DATE_FORMAT
    out = df.copy()
    parsed = parse_dates(out[column])
    out[column] = [d.strftime(fmt) if pd.notna(d) else None for d in parsed]
    return out


def process_strings(df, column, mode):
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    _check_columns(df, [column])
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式无效。")
    functions = {
        "upper": str.upper,
        "lower": str.lower,
        "title": str.title,
        "nospace": lambda text: _WHITESPACE.sub("", text),
        "filter": lambda text: _SPECIAL_CHARS.sub("", text),
    }
    func = functions[mode]
    out = df.copy()
    out[column] = out[column].map(
        lambda v: func(str(v)) if not _is_missing(v) else v
    )
    return out


def apply_format_rules(df, rules):
    """按顺序应用已配置的格式化规则。"""
    out = df.copy()
    for rule in rules:
        kind = rule["kind"]
        column = rule.get("column")
        if kind == "enum":
            out = replace_enum(out, column, rule["mapping"])
        elif kind == "numeric":
            out = format_numeric(out, column, rule["decimals"], rule["mode"])
        elif kind == "date":
            out = standardize_dates(out, column, rule["with_time"])
        elif kind == "string":
            out = process_strings(out, column, rule["mode"])
        else:
            raise ValueError(f"未知的格式化规则类型：{kind}")
    return out


def describe_rule(rule):
    """返回格式化规则的中文描述。"""
    kind = rule["kind"]
    column = rule.get("column")
    if kind == "enum":
        pairs = ", ".join(f"{k}→{v}" for k, v in rule["mapping"].items())
        return f"枚举替换 [{column}]: {pairs}"
    if kind == "numeric":
        return (f"数值格式化 [{column}]: {NUMERIC_LABELS[rule['mode']]}, "
                f"小数位={rule['decimals']}")
    if kind == "date":
        style = "日期时间" if rule["with_time"] else "日期"
        return f"日期标准化 [{column}]: {style}（ISO 8601）"
    if kind == "string":
        return f"字符串处理 [{column}]: {STRING_LABELS[rule['mode']]}"
    return f"未知规则 [{column}]"


# ---------------------------------------------------------------- 缺失值

def missing_summary(df):
    """按记录维度统计缺失情况。"""
    total = len(df)
    missing_records = int(df.isna().any(axis=1).sum())
    return {
        "total_records": total,
        "missing_records": missing_records,
        "complete_records": total - missing_records,
        "missing_ratio": missing_records / total if total else 0.0,
    }


def delete_missing(df, column):
    _check_columns(df, [column])
    return df.dropna(subset=[column]).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """
    缺失值处理。
    method: 'delete'（删除该字段缺失的记录）、'mean'、'median'、'mode'，
            或 'custom:<数值>'（自定义值填充）。填充仅适用于数值字段。
    返回处理后的 DataFrame（副本）。
    """
    _check_columns(df, [column])
    if method == "delete":
        return delete_missing(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型，仅数值字段支持缺失值填充。")

    series = df[column]
    if method == "mean":
        value = series.mean()
    elif method == "median":
        value = series.median()
    elif method == "mode":
        modes = series.mode()
        value = modes.iloc[0] if not modes.empty else np.nan
    elif isinstance(method, str) and method.startswith("custom:"):
        raw = method[len("custom:"):].strip()
        try:
            value = float(raw)
        except ValueError as exc:
            raise ValueError(f"自定义填充值必须为数值：{raw}") from exc
    else:
        raise ValueError(f"不支持的填充方式：{method}")

    if pd.isna(value):
        raise ValueError("无法计算填充值（该字段可能全部为缺失）。")
    out = df.copy()
    out[column] = series.fillna(value)
    return out


# ---------------------------------------------------------------- 异常值

def mark_outliers(df, column):
    """使用 IQR 标记异常值，新增 <字段>_is_outlier 列。"""
    _check_numeric_column(df, column)
    lower, upper, _, _ = iqr_bounds(df[column])
    out = df.copy()
    out[f"{column}_is_outlier"] = (df[column] < lower) | (df[column] > upper)
    return out


def handle_outliers(df, column, action):
    """
    异常值处理：mark（标记）、clip（截断至 IQR 边界）、
    median（替换为非异常值中位数）、remove（删除异常记录）。
    """
    _check_numeric_column(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式无效。")
    if action == "mark":
        return mark_outliers(df, column)

    lower, upper, _, _ = iqr_bounds(df[column])
    mask = (df[column] < lower) | (df[column] > upper)
    mask = mask.fillna(False).astype(bool)
    out = df.copy()
    if action == "remove":
        return out.loc[~mask].reset_index(drop=True)
    if action == "clip":
        out[column] = df[column].clip(lower, upper)
    else:
        median = df.loc[~mask, column].median()
        out.loc[mask, column] = median
    return out


def zscore_normalize(df, column, threshold):
    """Z-score 标准化，新增 <字段>_zscore 与 <字段>_zscore_outlier（|z| > 阈值）列。"""
    _check_numeric_column(df, column)
    if not isinstance(threshold, (int, float)) or threshold <= 0:
        raise ValueError("Z-score 阈值必须为大于 0 的数值。")
    series = df[column].astype(float)
    mean = series.mean()
    std = series.std()
    if pd.isna(std) or std == 0:
        z = pd.Series(0.0, index=df.index)
    else:
        z = (series - mean) / std
    out = df.copy()
    out[f"{column}_zscore"] = z
    out[f"{column}_zscore_outlier"] = z.abs() > threshold
    return out

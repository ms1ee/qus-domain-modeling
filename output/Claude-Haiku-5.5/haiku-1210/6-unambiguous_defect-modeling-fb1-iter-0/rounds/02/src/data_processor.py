"""数据格式操作与内容清洗模块。"""
import os
import re
from datetime import datetime

import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

import analysis

DELIMITER_MAP = {"comma": ",", "semicolon": ";", "space": " ", "tab": "\t"}
TEXT_MARK_MODES = ("none", "double", "single", "bracket")
DATE_PATTERNS = {
    "iso": "%Y-%m-%d",
    "iso_datetime": "%Y-%m-%d %H:%M:%S",
    "slash": "%Y/%m/%d",
    "cn": "%Y年%m月%d日",
    "compact": "%Y%m%d",
}
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
NUMERIC_MODES = ("fixed", "percent", "scientific")
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_HANDLING = ("mark", "remove", "cap", "median")
FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")


# ---------------------------------------------------------------- 工具函数
def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _is_numeric(series):
    return is_numeric_dtype(series) and not is_bool_dtype(series)


def _check_numeric(df, column):
    _check_column(df, column)
    if not _is_numeric(df[column]):
        raise ValueError(f"字段 {column} 不是数值型，无法使用该操作。")


def resolve_delimiter(value):
    """将分隔符名称或符号解析为实际分隔符。"""
    if value in DELIMITER_MAP:
        return DELIMITER_MAP[value]
    if value in DELIMITER_MAP.values():
        return value
    raise ValueError(f"不支持的分隔符：{value}")


# ---------------------------------------------------------------- 缺失值
def handle_missing_values_fill(df, column, method):
    """
    按指定方法填充缺失值并返回新的 DataFrame。
    method 可选：mean / median / mode / zero / ffill / bfill / const:<值>
    """
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    text = str(method).strip()
    key = text.lower()
    if key.startswith("const:"):
        value = text[len("const:"):]
        if _is_numeric(series):
            try:
                value = float(value)
            except ValueError:
                raise ValueError("数值字段的常量填充值必须为数字。")
        result[column] = series.fillna(value)
    elif key == "mean":
        _check_numeric(df, column)
        result[column] = series.fillna(series.mean())
    elif key == "median":
        _check_numeric(df, column)
        result[column] = series.fillna(series.median())
    elif key == "mode":
        mode_values = series.mode(dropna=True)
        if mode_values.empty:
            raise ValueError("该字段没有可用的众数（全部为缺失值）。")
        result[column] = series.fillna(mode_values.iloc[0])
    elif key == "zero":
        _check_numeric(df, column)
        result[column] = series.fillna(0)
    elif key == "ffill":
        result[column] = series.ffill()
    elif key == "bfill":
        result[column] = series.bfill()
    else:
        raise ValueError(
            "不支持的填充方法：{}。可选：mean, median, mode, zero, ffill, bfill, const:<值>".format(method)
        )
    return result


def delete_missing_rows(df, columns=None):
    """删除含缺失值的记录；columns 为空时检查全部字段。"""
    if columns:
        for col in columns:
            _check_column(df, col)
        return df.dropna(subset=list(columns)).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


def missing_statistics(df):
    """缺失值统计：按字段与按记录两个维度。"""
    total = len(df)
    by_field = pd.DataFrame({
        "字段": [str(c) for c in df.columns],
        "缺失数": df.isna().sum().values,
        "缺失率": df.isna().mean().values if total else np.zeros(df.shape[1]),
    })
    record_missing = df.isna().sum(axis=1) if df.shape[1] else pd.Series(dtype=int)
    records_with_missing = int((record_missing > 0).sum()) if total else 0
    return {
        "by_field": by_field,
        "total_records": total,
        "records_with_missing": records_with_missing,
        "record_missing_ratio": (records_with_missing / total) if total else 0.0,
    }


# ---------------------------------------------------------------- 行列转换
def row_to_column(df, key_field, value_field, mode="aggregate", connector=", ", prefix="", suffix=""):
    """
    行转列。
    aggregate：按关键字段聚合，每个键一行，值以连接符拼接；
    wide：关键字段的取值成为列名，同键的多个值按出现顺序纵向排列。
    """
    _check_column(df, key_field)
    _check_column(df, value_field)
    if key_field == value_field:
        raise ValueError("关键字段与值字段不能相同。")
    if mode not in ("aggregate", "wide"):
        raise ValueError("行转列模式无效，可选：aggregate 或 wide。")
    sub = df[[key_field, value_field]].dropna(subset=[key_field, value_field]).copy()
    if sub.empty:
        raise ValueError("没有可用于转换的数据（关键字段或值字段全部为空）。")
    sub[value_field] = sub[value_field].map(lambda v: f"{prefix}{v}{suffix}")
    if mode == "aggregate":
        grouped = sub.groupby(key_field, sort=False)[value_field].apply(
            lambda s: connector.join(s.astype(str))
        )
        return grouped.reset_index()
    sub["_seq"] = sub.groupby(key_field).cumcount()
    wide = sub.pivot(index="_seq", columns=key_field, values=value_field)
    wide.columns.name = None
    wide.index.name = None
    return wide.reset_index(drop=True)


def detect_delimiter(series):
    """在字段文本中自动识别分隔符（逗号/分号/空格/Tab），无法识别返回 None。"""
    sample = "\n".join(str(v) for v in series.dropna().head(200))
    candidates = [",", ";", "\t", " "]
    counts = {c: sample.count(c) for c in candidates}
    best = max(candidates, key=lambda c: counts[c])
    return best if counts[best] > 0 else None


def apply_text_mark(value, mode):
    """按文本标记模式包裹文本。"""
    if mode == "double":
        return f"\"{value}\""
    if mode == "single":
        return f"'{value}'"
    if mode == "bracket":
        return f"[{value}]"
    return value


def column_to_row(df, column, delimiter="auto", text_mark="none"):
    """
    列转行（逐行拆分）：将单元格按分隔符拆分为多行，其他字段保持不变。
    delimiter：auto / comma / semicolon / space / tab 或符号本身。
    text_mark：none / double / single / bracket。
    """
    _check_column(df, column)
    if text_mark not in TEXT_MARK_MODES:
        raise ValueError("文本标记模式无效，可选：none, double, single, bracket。")
    if delimiter in (None, "", "auto"):
        sep = detect_delimiter(df[column]) or ","
    else:
        sep = resolve_delimiter(delimiter)

    result = df.copy()

    def split_cell(v):
        if pd.isna(v):
            return []
        parts = str(v).split(sep)
        return [p.strip() for p in parts if p.strip() != ""]

    result[column] = result[column].map(split_cell)
    exploded = result.explode(column, ignore_index=True)
    exploded = exploded.dropna(subset=[column]).reset_index(drop=True)
    exploded[column] = exploded[column].map(lambda v: apply_text_mark(v, text_mark))
    return exploded


# ---------------------------------------------------------------- 格式化
def load_mapping_table(path):
    """读取映射表（CSV/Excel，第一列为原值，第二列为新值），返回字典。"""
    if not os.path.isfile(path):
        raise ValueError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 CSV 或 Excel 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    table = table.iloc[:, :2].dropna(subset=[table.columns[0]])
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射规则。")
    return mapping


def replace_enum_values(df, column, mapping):
    """枚举值替换：依据映射表替换，未匹配的值保持不变。"""
    _check_column(df, column)
    result = df.copy()
    result[column] = result[column].map(
        lambda v: mapping.get(str(v).strip(), v) if pd.notna(v) else v
    )
    return result


def format_numeric(df, column, mode="fixed", decimal_places=2):
    """数值格式化：fixed 固定小数位；percent 百分比字符串；scientific 科学计数法字符串。"""
    _check_numeric(df, column)
    if mode not in NUMERIC_MODES:
        raise ValueError("数值格式模式无效，可选：fixed, percent, scientific。")
    if not isinstance(decimal_places, int) or decimal_places < 0 or decimal_places > 10:
        raise ValueError("小数位数必须为 0~10 之间的整数。")
    result = df.copy()
    s = result[column]
    if mode == "fixed":
        result[column] = s.round(decimal_places)
    elif mode == "percent":
        result[column] = s.map(
            lambda v: f"{v * 100:.{decimal_places}f}%" if pd.notna(v) else v
        )
    else:
        result[column] = s.map(
            lambda v: f"{v:.{decimal_places}e}" if pd.notna(v) else v
        )
    return result


def standardize_dates(df, column, pattern="iso"):
    """日期标准化：pattern 为预设名称（iso/iso_datetime/slash/cn/compact）或自定义 strftime 格式。"""
    import warnings
    _check_column(df, column)
    if pattern in DATE_PATTERNS:
        fmt = DATE_PATTERNS[pattern]
    else:
        fmt = pattern
        if "%" not in fmt:
            raise ValueError("自定义日期格式必须包含 % 格式符，例如 %Y-%m-%d。")
    try:
        datetime(2000, 1, 2, 3, 4, 5).strftime(fmt)
    except ValueError:
        raise ValueError(f"无效的日期格式：{fmt}")
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result[column] = formatted.where(parsed.notna(), None)
    return result


def _apply_string_mode(text, mode):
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
    if mode == "filter_special":
        return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff\s]", "", text)
    return text


def process_strings(df, column, mode="strip"):
    """
    字符串处理。mode 可选：upper, lower, title, strip, remove_spaces, filter_special。
    多种模式可用 + 组合，按顺序依次执行，例如 strip+upper。
    """
    _check_column(df, column)
    modes = [m.strip().lower() for m in str(mode).split("+") if m.strip()]
    if not modes:
        raise ValueError("请指定字符串处理模式。")
    for m in modes:
        if m not in STRING_MODES:
            raise ValueError(f"不支持的字符串处理模式：{m}")

    def transform(v):
        if pd.isna(v):
            return v
        text = str(v)
        for m in modes:
            text = _apply_string_mode(text, m)
        return text

    result = df.copy()
    result[column] = result[column].map(transform)
    return result


def apply_formatting_rules(df, rules):
    """
    依次应用格式规则列表。每条规则为字典：
    {"type": "mapping", "column", "mapping"}
    {"type": "numeric", "column", "mode", "decimal_places"}
    {"type": "date", "column", "pattern"}
    {"type": "string", "column", "mode"}
    """
    result = df
    for rule in rules:
        rtype = rule.get("type")
        column = rule.get("column")
        if rtype == "mapping":
            result = replace_enum_values(result, column, rule["mapping"])
        elif rtype == "numeric":
            result = format_numeric(result, column, rule.get("mode", "fixed"),
                                    rule.get("decimal_places", 2))
        elif rtype == "date":
            result = standardize_dates(result, column, rule.get("pattern", "iso"))
        elif rtype == "string":
            result = process_strings(result, column, rule.get("mode", "strip"))
        else:
            raise ValueError(f"不支持的格式规则类型：{rtype}")
    return result


# ---------------------------------------------------------------- 异常值与标准化
def zscore_normalize(df, column, new_column=None):
    """Z-score 标准化，结果写入新字段（默认 <字段>_zscore）。"""
    _check_numeric(df, column)
    result = df.copy()
    series = df[column].astype(float)
    std = series.std(ddof=0)
    mean = series.mean()
    if pd.isna(std) or std == 0:
        z = series * 0.0
    else:
        z = (series - mean) / std
    result[new_column or f"{column}_zscore"] = z
    return result


def detect_outlier_mask(df, column, method="iqr", threshold=3.0):
    """返回异常值布尔掩码。method: iqr（四分位距）或 zscore（Z-score 阈值）。"""
    _check_numeric(df, column)
    if method not in OUTLIER_METHODS:
        raise ValueError("异常值检测方法无效，可选：iqr 或 zscore。")
    series = df[column].astype(float)
    if method == "iqr":
        _, _, lower, upper = analysis.iqr_bounds(series)
        if pd.isna(lower):
            return pd.Series(False, index=df.index)
        mask = (series < lower) | (series > upper)
    else:
        std = series.std(ddof=0)
        if pd.isna(std) or std == 0:
            return pd.Series(False, index=df.index)
        mask = ((series - series.mean()) / std).abs() > threshold
    return mask.fillna(False).astype(bool)


def handle_outliers(df, column, method="iqr", handling="mark", threshold=3.0):
    """
    异常值处理：
    mark 新增标记列；remove 删除异常记录；cap 截断到边界值；median 替换为中位数。
    """
    _check_numeric(df, column)
    if handling not in OUTLIER_HANDLING:
        raise ValueError("异常值处理方式无效，可选：mark, remove, cap, median。")
    series = df[column].astype(float)
    mask = detect_outlier_mask(df, column, method, threshold)
    if method == "iqr":
        _, _, lower, upper = analysis.iqr_bounds(series)
    else:
        mean = series.mean()
        std = series.std(ddof=0)
        lower, upper = mean - threshold * std, mean + threshold * std
    result = df.copy()
    if handling == "mark":
        result[f"{column}_是否异常"] = mask
    elif handling == "remove":
        result = result[~mask].reset_index(drop=True)
    elif handling == "cap":
        result[column] = series.mask(mask, series.clip(lower, upper))
    else:
        result[column] = series.mask(mask, series.median())
    return result

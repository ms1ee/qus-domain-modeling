"""数据处理模块：行列转换、数据格式化、缺失值处理与异常值处理。"""
import json
import os
import re
import warnings

import numpy as np
import pandas as pd

from analysis import (
    IQR_MULTIPLIER,
    ZSCORE_THRESHOLD,
    is_numerical_series,
    iqr_bounds,
    outlier_mask,
    zscore_bounds,
    zscore_normalize_series,
)

DELIMITER_CANDIDATES = [",", ";", "\t", " "]
QUOTE_MODES = ("none", "all", "non_numeric", "minimal")
NUMERIC_STYLES = ("fixed", "percent", "scientific")
DATE_FORMATS = {"iso": "%Y-%m-%d", "iso_datetime": "%Y-%m-%dT%H:%M:%S"}
STRING_MODES = {
    "upper": str.upper,
    "lower": str.lower,
    "title": str.title,
    "strip": str.strip,
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "filter_special": lambda s: re.sub(r"[^\w\s]", "", s),
}
FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero")
DETECTION_METHODS = ("iqr", "zscore")
OUTLIER_ACTIONS = ("mark", "clip", "nan", "remove")


def _check_columns(df, columns):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame 类型")
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError("字段不存在：" + "、".join(str(c) for c in missing))


def _check_numeric(df, column):
    _check_columns(df, [column])
    if not is_numerical_series(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段")


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def detect_delimiter(values):
    """自动识别常见分隔符（逗号/分号/空格/Tab），无法识别时返回 None。"""
    counts = {d: 0 for d in DELIMITER_CANDIDATES}
    for value in values:
        if value is None or pd.isna(value):
            continue
        text = str(value)
        for d in DELIMITER_CANDIDATES:
            counts[d] += text.count(d)
    best = max(counts, key=lambda d: counts[d])
    if counts[best] == 0:
        return None
    return best


def _is_number_text(text):
    try:
        float(text)
        return True
    except ValueError:
        return False


def quote_value(item, mode="none", quote_char='"', delimiter=","):
    """按文本标记模式为条目添加引号。

    mode: none(不加) / all(全部) / non_numeric(仅非数值) / minimal(仅含特殊字符时)。
    """
    if quote_char not in ('"', "'"):
        raise ValueError("文本标记符号仅支持双引号或单引号")
    if mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记模式：{mode}")
    if mode == "none":
        return item
    if mode == "all":
        need = True
    elif mode == "non_numeric":
        need = not _is_number_text(item)
    else:
        special = (delimiter, quote_char, " ", "\t", "\n", "\r")
        need = any(ch and ch in item for ch in special)
    if not need:
        return item
    return quote_char + item.replace(quote_char, quote_char * 2) + quote_char


def rows_to_columns(df, key_column, value_column, header_column=None,
                    connector=", ", prefix="", suffix=""):
    """行转列：按聚合键合并值字段；若指定列标题字段则透视为多列。"""
    needed = [key_column, value_column] + ([header_column] if header_column else [])
    _check_columns(df, needed)
    if len(set(needed)) != len(needed):
        raise ValueError("聚合键、值字段与列标题字段不能是同一字段")
    work = df[needed].dropna(subset=[value_column]).copy()
    work[value_column] = work[value_column].map(lambda v: f"{prefix}{v}{suffix}")
    if header_column is None:
        return (
            work.groupby(key_column, sort=False)[value_column]
            .agg(lambda s: connector.join(s.tolist()))
            .reset_index()
        )
    work[header_column] = work[header_column].astype(str)
    result = (
        work.groupby([key_column, header_column], sort=False)[value_column]
        .agg(lambda s: connector.join(s.tolist()))
        .unstack(header_column)
        .reset_index()
    )
    result.columns.name = None
    return result


def columns_to_rows(df, columns, delimiter=None, quote_mode="none", quote_char='"',
                    prefix="", suffix="", connector=""):
    """列转行：按分隔符逐项拆分字段值，每个条目生成一行。

    delimiter 为 None 时自动识别；connector 非空时，value 列为 字段名+connector+值。
    """
    if isinstance(columns, str):
        columns = [columns]
    columns = list(columns)
    if not columns:
        raise ValueError("请至少选择一个待拆分的字段")
    _check_columns(df, columns)
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记模式：{quote_mode}")
    if delimiter is None:
        values = []
        for col in columns:
            values.extend(df[col].dropna().tolist())
        delimiter = detect_delimiter(values)
        if delimiter is None:
            raise ValueError("无法自动识别分隔符，请手动指定分隔符")
    id_columns = [c for c in df.columns if c not in columns]
    rows = []
    for record in df.to_dict("records"):
        base = {c: record[c] for c in id_columns}
        for col in columns:
            value = record[col]
            if pd.isna(value):
                continue
            for item in str(value).split(delimiter):
                item = item.strip()
                if not item:
                    continue
                formatted = prefix + quote_value(item, quote_mode, quote_char, delimiter) + suffix
                row = dict(base)
                row["field"] = col
                row["value"] = f"{col}{connector}{formatted}" if connector else formatted
                rows.append(row)
    return pd.DataFrame(rows, columns=id_columns + ["field", "value"])


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def load_mapping_file(path):
    """读取枚举映射表（json / csv / xlsx），第一列为原始值，第二列为目标值。"""
    if not os.path.isfile(path):
        raise ValueError(f"映射文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("JSON 映射文件必须是对象（键值对）格式")
        return {str(k): ("" if v is None else str(v)) for k, v in data.items()}
    if ext == ".csv":
        try:
            frame = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        except UnicodeDecodeError:
            frame = pd.read_csv(path, dtype=str, encoding="gbk")
    elif ext in (".xlsx", ".xls"):
        frame = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 json/csv/xlsx/xls 格式")
    if frame.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原始值、目标值")
    mapping = {}
    for key, value in zip(frame.iloc[:, 0], frame.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise ValueError("映射表为空")
    return mapping


def replace_enum(df, column, mapping):
    """枚举值替换：根据映射表替换字段中的取值，未匹配的保持不变。"""
    _check_columns(df, [column])
    if not mapping:
        raise ValueError("映射表为空，无法执行替换")
    result = df.copy()

    def _map(value):
        if pd.isna(value):
            return value
        key = str(value)
        return mapping[key] if key in mapping else value

    result[column] = result[column].map(_map)
    return result


def format_numeric(df, column, decimals=2, style="fixed"):
    """数值格式化：固定小数位 / 百分比 / 科学计数法。"""
    _check_numeric(df, column)
    if not isinstance(decimals, int) or decimals < 0 or decimals > 15:
        raise ValueError("小数位数必须为 0 到 15 之间的整数")
    if style not in NUMERIC_STYLES:
        raise ValueError(f"不支持的数值格式：{style}")
    result = df.copy()
    if style == "fixed":
        result[column] = result[column].round(decimals)
        return result

    def _fmt(value):
        if pd.isna(value):
            return value
        if style == "percent":
            return f"{value * 100:.{decimals}f}%"
        return f"{value:.{decimals}e}"

    result[column] = result[column].map(_fmt)
    return result


def standardize_dates(df, column, fmt="iso"):
    """日期标准化：支持 ISO 8601 日期/日期时间，或自定义 strftime 格式。"""
    _check_columns(df, [column])
    pattern = DATE_FORMATS.get(fmt, fmt)
    try:
        pd.Timestamp("2000-01-01").strftime(pattern)
    except ValueError as exc:
        raise ValueError(f"无效的日期格式：{fmt}") from exc
    source = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(source, errors="coerce")
    formatted = parsed.dt.strftime(pattern)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), source)
    return result


def process_strings(df, column, mode):
    """字符串处理：大小写转换、去空格、特殊字符过滤。"""
    _check_columns(df, [column])
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理模式：{mode}")
    func = STRING_MODES[mode]
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else func(str(v))
    )
    return result


def apply_format_rule(df, rule):
    """依据规则字典执行一次格式化操作，用于导出时批量应用。"""
    kind = rule.get("type")
    if kind == "enum":
        return replace_enum(df, rule["column"], rule["mapping"])
    if kind == "number":
        return format_numeric(df, rule["column"], rule.get("decimals", 2), rule.get("style", "fixed"))
    if kind == "date":
        return standardize_dates(df, rule["column"], rule.get("fmt", "iso"))
    if kind == "string":
        return process_strings(df, rule["column"], rule["mode"])
    raise ValueError(f"未知的格式化规则类型：{kind}")


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def missing_statistics(df):
    """缺失值统计：按字段与按记录两个维度。"""
    total_rows = len(df)
    missing_counts = df.isna().sum()
    by_field = pd.DataFrame({
        "字段": [str(c) for c in df.columns],
        "缺失数量": missing_counts.values.astype(int),
        "缺失比例": (missing_counts.values / total_rows) if total_rows else np.zeros(len(df.columns)),
    })
    per_row = df.isna().sum(axis=1)
    records_with_missing = int((per_row > 0).sum())
    by_record = (
        per_row.value_counts().sort_index()
        .rename_axis("缺失字段数")
        .reset_index(name="记录数")
    )
    summary = {
        "总记录数": total_rows,
        "含缺失值记录数": records_with_missing,
        "含缺失值记录比例": (records_with_missing / total_rows) if total_rows else 0.0,
    }
    return {"by_field": by_field, "by_record": by_record, "summary": summary}


def drop_missing(df, columns=None, how="any"):
    """删除含缺失值的记录；how 为 any（任一缺失）或 all（全部缺失）。"""
    if how not in ("any", "all"):
        raise ValueError("删除规则仅支持 any 或 all")
    if columns:
        _check_columns(df, columns)
    return df.dropna(subset=columns or None, how=how).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """按指定方法填充字段缺失值，返回填充后的 DataFrame（副本）。"""
    _check_columns(df, [column])
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方式：{method}")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median"):
        if not is_numerical_series(series):
            raise ValueError("均值/中位数填充仅适用于数值型字段")
        fill_value = series.mean() if method == "mean" else series.median()
        result[column] = series.fillna(fill_value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有有效众数，无法填充")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    else:
        result[column] = series.fillna(0)
    return result


# ---------------------------------------------------------------------------
# 异常值处理与标准化
# ---------------------------------------------------------------------------

def zscore_normalize_column(df, column, new_column=None):
    """Z-score标准化，结果写入新字段（默认 字段名_zscore）。"""
    _check_numeric(df, column)
    target = new_column or f"{column}_zscore"
    result = df.copy()
    result[target] = zscore_normalize_series(df[column])
    return result


def handle_outliers(df, column, detection="iqr", action="mark", threshold=None):
    """异常值处理。

    detection: iqr 或 zscore；threshold 为 IQR 倍数（默认1.5）或 Z 阈值（默认3.0）。
    action: mark(标记) / clip(截断到边界) / nan(替换为空值) / remove(删除记录)。
    返回 (处理后的DataFrame, 异常值数量)。
    """
    _check_numeric(df, column)
    if detection not in DETECTION_METHODS:
        raise ValueError(f"不支持的检测方法：{detection}")
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的处理方式：{action}")
    series = df[column]
    if detection == "iqr":
        multiplier = IQR_MULTIPLIER if threshold is None else float(threshold)
        if multiplier <= 0:
            raise ValueError("IQR 倍数必须大于 0")
        lower, upper = iqr_bounds(series, multiplier)
    else:
        limit = ZSCORE_THRESHOLD if threshold is None else float(threshold)
        if limit <= 0:
            raise ValueError("Z-score 阈值必须大于 0")
        lower, upper = zscore_bounds(series, limit)
    mask = outlier_mask(series, lower, upper)
    count = int(mask.sum())
    result = df.copy()
    if action == "mark":
        result[f"{column}_is_outlier"] = mask
    elif action == "clip":
        new_values = series.astype(float).copy()
        new_values[mask & (new_values < lower)] = lower
        new_values[mask & (new_values > upper)] = upper
        result[column] = new_values
    elif action == "nan":
        new_values = series.astype(float).copy()
        new_values[mask] = np.nan
        result[column] = new_values
    else:
        result = result.loc[~mask].reset_index(drop=True)
    return result, count

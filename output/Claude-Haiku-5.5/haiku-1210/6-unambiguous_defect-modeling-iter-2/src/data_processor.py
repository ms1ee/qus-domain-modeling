"""数据格式操作与数据内容清洗模块：行列转换、格式化、缺失值处理及异常值处理。"""
import os
import re
import warnings
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd

import analysis
import data_loader

DELIMITER_CANDIDATES = [",", ";", " ", "\t"]
TEXT_MARKING_MODES = ("none", "all", "minimal")
FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
NUMBER_FORMATS = ("fixed", "percent", "scientific")
DATE_FORMAT_PRESETS = {
    "iso": "%Y-%m-%d",
    "iso_datetime": "%Y-%m-%dT%H:%M:%S",
    "slash": "%Y/%m/%d",
    "cn": "%Y年%m月%d日",
    "dmy": "%d/%m/%Y",
}
OUTLIER_DETECTION = ("iqr", "zscore")
OUTLIER_HANDLING = ("mark", "remove", "median", "cap")


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


# ---------------- 缺失值 ----------------

def handle_missing_values_fill(df, column, method):
    """使用指定方法填充字段缺失值，返回填充后的 DataFrame。"""
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median"):
        if not pd.api.types.is_numeric_dtype(series):
            raise ValueError("均值/中位数填充仅适用于数值字段")
        if series.dropna().empty:
            raise ValueError("字段全部为缺失值，无法计算填充值")
        value = series.mean() if method == "mean" else series.median()
        result[column] = series.fillna(value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("字段全部为缺失值，无法计算众数")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    else:
        result[column] = series.bfill()
    return result


def missing_field_statistics(df):
    """按字段统计缺失数量与缺失比例（索引为字段名）。"""
    total = len(df)
    counts = df.isna().sum()
    if total:
        proportions = counts / total
    else:
        proportions = counts * 0.0
    return pd.DataFrame({
        "missing_count": counts.astype(int),
        "missing_proportion": proportions.astype(float),
    })


def missing_record_statistics(df):
    """按记录统计缺失情况。"""
    total = len(df)
    missing_records = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "total_records": total,
        "missing_records": missing_records,
        "complete_records": total - missing_records,
        "missing_record_proportion": (missing_records / total) if total else 0.0,
    }


def delete_missing_values(df, columns=None):
    """删除含缺失值的记录。columns 为空时检查所有字段。"""
    if columns:
        for col in columns:
            _check_column(df, col)
    return df.dropna(subset=columns or None).reset_index(drop=True)


# ---------------- 行列转换 ----------------

def row_to_column(df, key_column, value_column, connector=",", prefix="", suffix=""):
    """行转列：按聚合键分组，将值字段的多行值用连接符合并为一行。"""
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键与值字段不能相同")
    data = df[[key_column, value_column]].dropna(subset=[key_column, value_column])

    def join_values(values):
        return connector.join(f"{prefix}{v}{suffix}" for v in values.astype(str))

    grouped = data.groupby(key_column, sort=False)[value_column].agg(join_values)
    return grouped.reset_index()


def detect_delimiter(series):
    """自动识别字段中出现次数最多的分隔符（逗号/分号/空格/Tab）。"""
    samples = [str(v) for v in series.dropna()]
    best, best_count = ",", 0
    for delimiter in DELIMITER_CANDIDATES:
        count = sum(s.count(delimiter) for s in samples)
        if count > best_count:
            best, best_count = delimiter, count
    return best


def _strip_quotes(token):
    token = token.strip()
    if len(token) >= 2 and token[0] == token[-1] and token[0] in "\"'":
        token = token[1:-1]
    return token.strip()


def _mark_text(token, mode, quote):
    if mode == "all":
        return f"{quote}{token.replace(quote, quote * 2)}{quote}"
    if mode == "minimal":
        special = quote in token or any(ch in token for ch in ",;\t\n ")
        if special:
            return f"{quote}{token.replace(quote, quote * 2)}{quote}"
    return token


def column_to_row(df, column, delimiter=None, text_marking="none",
                  quote_char='"', prefix="", suffix=""):
    """列转行：按分隔符拆分字段值，每个拆分结果独占一行，并可添加文本标记、前缀与后缀。"""
    _check_column(df, column)
    if text_marking not in TEXT_MARKING_MODES:
        raise ValueError(f"不支持的文本标记模式：{text_marking}")
    if quote_char not in ('"', "'"):
        raise ValueError("引号类型仅支持双引号或单引号")
    if delimiter is None:
        delimiter = detect_delimiter(df[column])

    def split_value(value):
        if pd.isna(value):
            return []
        text = str(value)
        parts = text.split() if delimiter == " " else text.split(delimiter)
        tokens = [_strip_quotes(p) for p in parts]
        return [
            f"{prefix}{_mark_text(t, text_marking, quote_char)}{suffix}"
            for t in tokens if t
        ]

    result = df.copy()
    result[column] = df[column].map(split_value)
    result = result.explode(column, ignore_index=True)
    return result.dropna(subset=[column]).reset_index(drop=True)


# ---------------- 数据格式化 ----------------

def load_mapping_table(file_path):
    """读取枚举映射表（第一列为原值，第二列为新值，首行为表头）。"""
    path = file_path.strip().strip('"').strip("'")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        table = pd.read_excel(path)
    elif ext == ".csv":
        table = pd.read_csv(path, encoding="utf-8-sig")
    else:
        raise ValueError("映射表仅支持 .xlsx/.xls/.csv 格式")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）")
    mapping = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(key):
            continue
        if isinstance(key, float) and key.is_integer():
            key = int(key)
        mapping[str(key).strip()] = value
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系")
    return mapping


def replace_enum_values(df, column, mapping):
    """根据映射表替换枚举值，未出现在映射表中的值保持不变。"""
    _check_column(df, column)
    result = df.copy()

    def replace(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result[column] = result[column].map(replace)
    return result


def format_numeric(df, column, decimal_places=2, number_format="fixed"):
    """数值格式化：定点小数、百分比或科学计数法。"""
    _check_column(df, column)
    if number_format not in NUMBER_FORMATS:
        raise ValueError(f"不支持的数值格式：{number_format}")
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须为 0 至 10 之间的整数")
    numeric = pd.to_numeric(df[column], errors="coerce")
    if numeric.notna().sum() == 0:
        raise ValueError(f"字段 {column} 不是数值型字段")
    result = df.copy()
    if number_format == "fixed":
        result[column] = numeric.round(decimal_places)
    else:
        def fmt(value):
            if pd.isna(value):
                return np.nan
            if number_format == "percent":
                return f"{value * 100:.{decimal_places}f}%"
            return f"{value:.{decimal_places}e}"

        result[column] = numeric.map(fmt)
    return result


def standardize_dates(df, column, date_format="%Y-%m-%d"):
    """日期标准化：按指定格式（默认 ISO 8601）输出，无法识别的值保持原样。"""
    _check_column(df, column)
    original = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    if original.notna().sum() > 0 and parsed.notna().sum() == 0:
        raise ValueError(f"字段 {column} 中没有可识别的日期")
    formatted = parsed.dt.strftime(date_format)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), original)
    return result


STRING_TRANSFORMS = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "title": lambda s: s.title(),
    "strip": lambda s: s.strip(),
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "filter_special": lambda s: re.sub(r"[^\w\u4e00-\u9fff]", "", s),
}


def process_strings(df, column, mode):
    """字符串处理：大小写转换、去空格、特殊字符过滤。"""
    _check_column(df, column)
    if mode not in STRING_TRANSFORMS:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    func = STRING_TRANSFORMS[mode]
    result = df.copy()
    result[column] = df[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


@dataclass
class FormattingRule:
    decimal_places: int = 2
    number_format: str = "fixed"
    date_format: Optional[str] = None
    string_mode: Optional[str] = None


def apply_formatting_rule(df, rule, field_types=None):
    """按格式化规则处理整个数据集；无法应用的字段会被跳过。"""
    if field_types is None:
        field_types = {c: data_loader.infer_field_type(df[c]) for c in df.columns}
    result = df
    for col in df.columns:
        field_type = field_types.get(col)
        try:
            if field_type == "numerical":
                result = format_numeric(result, col, rule.decimal_places, rule.number_format)
            elif field_type == "date" and rule.date_format:
                result = standardize_dates(result, col, rule.date_format)
            elif field_type == "categorical" and rule.string_mode:
                result = process_strings(result, col, rule.string_mode)
        except (ValueError, KeyError):
            continue
    return result


# ---------------- 数据内容清洗：标准化与异常值 ----------------

def zscore_normalize(df, column, new_column=None):
    """Z-score 标准化，结果写入新列（默认 字段名_zscore）。"""
    numeric = analysis.numeric_series(df, column)
    mean = numeric.mean()
    std = numeric.std(ddof=1)
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为0，无法进行Z-score转换")
    result = df.copy()
    target = new_column or f"{column}_zscore"
    result[target] = (numeric - mean) / std
    return result


def handle_outliers(df, column, detection="iqr", handling="mark", threshold=3.0):
    """异常值处理：标记、删除、中位数替换或截断到边界。"""
    if detection == "iqr":
        mask = analysis.iqr_outlier_mask(df, column)
    elif detection == "zscore":
        mask = analysis.zscore_outlier_mask(df, column, threshold)
    else:
        raise ValueError(f"不支持的异常值检测方法：{detection}")
    if handling not in OUTLIER_HANDLING:
        raise ValueError(f"不支持的异常值处理方式：{handling}")

    result = df.copy()
    if handling == "mark":
        result[f"{column}_is_outlier"] = mask
    elif handling == "remove":
        result = df.loc[~mask].reset_index(drop=True)
    else:
        numeric = analysis.numeric_series(df, column)
        if handling == "median":
            normal = numeric[~mask].dropna()
            if normal.empty:
                raise ValueError("去除异常值后没有可用数据计算中位数")
            result[column] = numeric.mask(mask, normal.median())
        else:
            if detection == "iqr":
                lower, upper = analysis.iqr_bounds(numeric.dropna())
            else:
                mean = numeric.mean()
                std = numeric.std(ddof=1)
                lower, upper = mean - threshold * std, mean + threshold * std
            result[column] = numeric.clip(lower, upper)
    return result

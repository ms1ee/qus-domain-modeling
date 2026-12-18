"""数据格式操作、数据清洗与异常值处理模块。"""

import re
import warnings

import numpy as np
import pandas as pd

from src.analysis import outlier_bounds, outlier_mask
from src.data_io import detect_column_type

FILL_METHODS = ("mean", "median", "mode")
QUOTE_MARKS = {"single": "'", "double": '"', "none": ""}
NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODES = {
    "upper": lambda text: text.upper(),
    "lower": lambda text: text.lower(),
    "title": lambda text: text.title(),
    "trim": lambda text: re.sub(r"\s+", " ", text).strip(),
    "remove_spaces": lambda text: re.sub(r"\s+", "", text),
    "filter_special": lambda text: re.sub(r"[^\w\s]", "", text),
}
OUTLIER_ACTIONS = ("mark", "median", "mean", "clip")
MARK_SUFFIX = "_异常标记"
ZSCORE_SUFFIX = "_Z分数"
ZSCORE_FLAG_SUFFIX = "_Z异常标记"


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _check_numeric(df, column):
    _check_column(df, column)
    series = df[column]
    if not pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        raise ValueError(f"字段“{column}”不是数值型字段。")


def _wrap_item(value, quote_mode, prefix, suffix):
    """对单个值进行文本标记并添加前后缀。"""
    missing = bool(pd.isna(value))
    text = "" if missing else str(value)
    mark = QUOTE_MARKS[quote_mode]
    if mark and not missing:
        text = f"{mark}{text}{mark}"
    return f"{prefix}{text}{suffix}"


def _mode_first_occurrence(series):
    """计算众数：出现次数最多者；次数相同时取最先出现的值。"""
    values = series.dropna().tolist()
    if not values:
        return np.nan
    counts = {}
    order = []
    for value in values:
        if value not in counts:
            counts[value] = 0
            order.append(value)
        counts[value] += 1
    best = order[0]
    for value in order:
        if counts[value] > counts[best]:
            best = value
    return best


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def missing_statistics(df):
    """按记录维度统计缺失情况。"""
    total = len(df)
    rows_with_missing = int(df.isna().any(axis=1).sum())
    return {
        "总记录数": total,
        "含缺失值记录数": rows_with_missing,
        "完整记录数": total - rows_with_missing,
        "含缺失值记录占比": (rows_with_missing / total) if total else 0.0,
        "缺失单元格数": int(df.isna().sum().sum()),
    }


def delete_missing_rows(df, columns=None):
    """删除含缺失值的记录，可仅考虑指定字段。"""
    if columns:
        for column in columns:
            _check_column(df, column)
    return df.dropna(subset=list(columns) if columns else None).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """填充数值字段的缺失值。

    method 可为 "mean"（均值）、"median"（中位数）、"mode"（众数，次数相同取最先出现者），
    或任意可转换为数字的字符串（作为自定义填充值）。返回填充后的 DataFrame 副本。
    """
    _check_numeric(df, column)
    result = df.copy()
    series = df[column]
    key = str(method).strip().lower()
    if key == "mean":
        value = series.mean()
    elif key == "median":
        value = series.median()
    elif key == "mode":
        value = _mode_first_occurrence(series)
    else:
        try:
            value = float(str(method).strip())
        except ValueError as exc:
            raise ValueError(f"不支持的填充方式：{method}") from exc
    if pd.isna(value):
        raise ValueError(f"无法计算字段“{column}”的填充值（可能全部为缺失值）。")
    result[column] = series.fillna(value)
    return result


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def row_to_column(df, key_column, value_column, delimiter=",", connector="", prefix="", suffix=""):
    """行转列：按关键字段分组，将值字段合并为一个字符串。

    每个值格式为 prefix + 值 + suffix，值之间的分隔为 connector + delimiter。
    返回包含关键字段与合并结果字段的 DataFrame。
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("关键字段与值字段不能相同。")
    separator = connector + delimiter

    def join_values(values):
        return separator.join(_wrap_item(v, "none", prefix, suffix) for v in values)

    grouped = df.groupby(key_column, sort=False, dropna=False)[value_column]
    return grouped.agg(join_values).reset_index()


def column_to_row(df, columns, quote_mode="none", connector="", prefix="", suffix=""):
    """列转行（逐行模式）：将每行所选字段合并为一个字符串，固定使用逗号分隔。

    quote_mode 可为 "single"（单引号）、"double"（双引号）或 "none"（不加标记）。
    返回仅包含“合并结果”字段的 DataFrame。
    """
    if quote_mode not in QUOTE_MARKS:
        raise ValueError(f"不支持的文本标记方式：{quote_mode}")
    if not columns:
        raise ValueError("请至少选择一个字段。")
    for column in columns:
        _check_column(df, column)
    separator = connector + ","
    lines = []
    for values in df[list(columns)].itertuples(index=False, name=None):
        items = [_wrap_item(v, quote_mode, prefix, suffix) for v in values]
        lines.append(separator.join(items))
    return pd.DataFrame({"合并结果": lines})


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def map_enum_values(df, column, mapping):
    """枚举值替换：mapping 为 {原值: 新值}，未匹配的值保持不变。"""
    _check_column(df, column)
    normalized = {str(key).strip(): value for key, value in mapping.items()}

    def replace(value):
        if pd.isna(value):
            return value
        if isinstance(value, float) and value.is_integer():
            key = str(int(value))
        else:
            key = str(value).strip()
        return normalized.get(key, value)

    result = df.copy()
    result[column] = df[column].map(replace)
    return result


def format_numeric(df, column, decimals=2, number_format="decimal"):
    """数值格式化：小数位数、百分比或科学计数法。

    百分比与科学计数法会将结果转换为文本。
    """
    _check_numeric(df, column)
    if number_format not in NUMBER_FORMATS:
        raise ValueError(f"不支持的数值格式：{number_format}")
    if not 0 <= decimals <= 15:
        raise ValueError("小数位数应在 0 到 15 之间。")
    series = df[column]
    result = df.copy()
    if number_format == "decimal":
        result[column] = series.round(decimals)
    elif number_format == "percent":
        result[column] = series.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%"
        )
    else:
        result[column] = series.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}e}"
        )
    return result


def standardize_dates(df, column):
    """日期标准化为 ISO 8601 格式（YYYY-MM-DD，含时间时为 YYYY-MM-DDTHH:MM:SS）。

    无法解析的值保持原样。
    """
    _check_column(df, column)
    original = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    valid = parsed.dropna()
    has_time = bool(len(valid) and (valid != valid.dt.normalize()).any())
    pattern = "%Y-%m-%dT%H:%M:%S" if has_time else "%Y-%m-%d"
    formatted = parsed.dt.strftime(pattern)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), original)
    return result


def process_strings(df, column, mode):
    """字符串处理：upper、lower、title、trim、remove_spaces、filter_special。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    func = STRING_MODES[mode]
    result = df.copy()
    result[column] = df[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


def apply_formatting(df, config):
    """按格式化规则配置处理整个数据集，返回新的 DataFrame。

    config 支持的键：
      - mappings: {字段名: {原值: 新值}}
      - decimals: 小数位数（默认 2）
      - number_format: None / "decimal" / "percent" / "scientific"
      - standardize_dates: 是否进行日期标准化
      - string_mode: None 或字符串处理方式
    """
    result = df.copy()
    if not config:
        return result
    original_types = {column: detect_column_type(df[column]) for column in df.columns}
    for column, mapping in (config.get("mappings") or {}).items():
        if column in result.columns and mapping:
            result = map_enum_values(result, column, mapping)
    number_format = config.get("number_format")
    decimals = config.get("decimals", 2)
    for column in list(result.columns):
        column_type = original_types.get(column)
        if (column_type == "numerical" and number_format
                and pd.api.types.is_numeric_dtype(result[column])):
            result = format_numeric(result, column, decimals, number_format)
        elif column_type == "date" and config.get("standardize_dates"):
            result = standardize_dates(result, column)
        elif column_type == "text" and config.get("string_mode"):
            result = process_strings(result, column, config["string_mode"])
    return result


# ---------------------------------------------------------------------------
# 异常值处理
# ---------------------------------------------------------------------------

def handle_outliers(df, column, method="iqr", threshold=3.0, action="mark"):
    """异常值处理。

    method: "iqr" 或 "zscore"（zscore 使用 threshold）。
    action: "mark"（新增异常标记列）、"median"/"mean"（替换为正常值的中位数/均值）、
            "clip"（截断到边界）。
    """
    _check_numeric(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}")
    series = df[column]
    mask = outlier_mask(series, method, threshold)
    result = df.copy()
    if action == "mark":
        result[column + MARK_SUFFIX] = mask.to_numpy()
        return result
    if action == "clip":
        low, high = outlier_bounds(series, method, threshold)
        result[column] = series.clip(lower=low, upper=high)
        return result
    normal_values = series[~mask]
    if normal_values.empty:
        raise ValueError("没有正常值可用于计算替换值。")
    replacement = normal_values.median() if action == "median" else normal_values.mean()
    result[column] = series.mask(mask, replacement)
    return result


def mark_outliers(df, column, method="iqr", threshold=3.0):
    """标记异常值，新增“<字段>_异常标记”布尔列。"""
    return handle_outliers(df, column, method, threshold, "mark")


def zscore_normalize(df, column, threshold=3.0):
    """Z-score 标准化：新增“<字段>_Z分数”列，并以阈值标记“<字段>_Z异常标记”。"""
    _check_numeric(df, column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    series = df[column].astype(float)
    mean = series.mean()
    std = series.std()
    if pd.isna(std):
        z_scores = pd.Series(np.nan, index=series.index)
    elif std == 0:
        z_scores = pd.Series(0.0, index=series.index)
    else:
        z_scores = (series - mean) / std
    result = df.copy()
    result[column + ZSCORE_SUFFIX] = z_scores
    result[column + ZSCORE_FLAG_SUFFIX] = (z_scores.abs() > threshold).fillna(False).astype(bool)
    return result

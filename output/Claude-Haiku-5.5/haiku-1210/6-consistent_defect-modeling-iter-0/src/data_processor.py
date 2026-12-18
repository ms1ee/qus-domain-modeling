"""数据格式操作与内容清洗：行列转换、枚举替换、格式化、缺失值与异常值处理。"""

import re
import warnings
from dataclasses import dataclass, field

import pandas as pd

from src import analysis
from src.data_io import DATA_DATE, DATA_TEXT, infer_data_type

MISSING_FILL_METHODS = ("mean", "median", "mode")
STRING_PROCESSING_MODES = ("none", "upper", "lower", "title", "remove_spaces", "filter_special")
TEXT_MARK_NONE = "none"
TEXT_MARK_SINGLE = "single_quote"
TEXT_MARK_DOUBLE = "double_quote"
TEXT_MARKING_MODES = (TEXT_MARK_NONE, TEXT_MARK_SINGLE, TEXT_MARK_DOUBLE)
ROW_TO_COLUMN_MODE = "row_to_column"
COLUMN_TO_ROW_MODE = "column_to_row"
COLUMN_TO_ROW_DELIMITER = ","          # 逐行模式下分隔符始终为逗号
ROW_RESULT_COLUMN = "转换结果"
OUTLIER_MARK_SUFFIX = "_是否异常"
ZSCORE_SUFFIX = "_标准化"
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_HANDLING_MODES = ("mark", "replace")


class ProcessingError(ValueError):
    """数据处理参数或字段不合法。"""


@dataclass
class TransformationConfig:
    mode: str = ROW_TO_COLUMN_MODE
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_marking_mode: str = TEXT_MARK_NONE


@dataclass
class FormattingRule:
    decimal_places: int = 2
    percentage: bool = False
    scientific_notation: bool = False
    date_format: str = "ISO8601"
    string_processing_mode: str = "none"
    enum_mappings: dict = field(default_factory=dict)   # {字段名: {原值: 新值}}


def _check_column(df, column):
    if column not in df.columns:
        raise ProcessingError(f"字段 '{column}' 不存在。")


def _require_numeric(df, column):
    _check_column(df, column)
    if not analysis.is_numeric_column(df[column]):
        raise ProcessingError(f"字段 '{column}' 不是数值型字段，无法执行该操作。")


def _to_text(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _apply_text_marking(text, mode):
    if mode == TEXT_MARK_SINGLE:
        return "'" + text.replace("'", "''") + "'"
    if mode == TEXT_MARK_DOUBLE:
        return '"' + text.replace('"', '""') + '"'
    return text


# ---------------------------------------------------------------- 缺失值

def count_missing_by_record(df):
    """按记录维度统计缺失情况（不提供逐字段缺失统计）。"""
    total = len(df)
    missing_per_record = df.isna().sum(axis=1)
    records_with_missing = int((missing_per_record > 0).sum())
    distribution = {
        int(k): int(v) for k, v in missing_per_record.value_counts().sort_index().items()
    }
    return {
        "total_records": total,
        "records_with_missing": records_with_missing,
        "missing_record_ratio": (records_with_missing / total) if total else 0.0,
        "missing_field_distribution": distribution,
    }


def delete_missing_records(df):
    """删除包含任意缺失值的记录。"""
    return df.dropna().reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """对数值字段填充缺失值。

    method 可为 "mean"、"median"、"mode"，或 "custom:<数值>" 形式的自定义值。
    """
    _require_numeric(df, column)
    result = df.copy()
    series = result[column]
    text = str(method).strip()
    if text == "mean":
        value = series.mean()
    elif text == "median":
        value = series.median()
    elif text == "mode":
        modes = series.mode()
        if modes.empty:
            raise ProcessingError(f"字段 '{column}' 没有可用于众数填充的有效值。")
        value = modes.iloc[0]
    elif text.lower().startswith("custom:"):
        raw = text[len("custom:"):].strip()
        try:
            value = float(raw)
        except ValueError:
            raise ProcessingError("自定义填充值必须为数值。")
    else:
        raise ProcessingError("不支持的填充方式，可选：mean、median、mode 或 custom:数值。")
    if pd.isna(value):
        raise ProcessingError(f"字段 '{column}' 全部为缺失值，无法计算填充值。")
    result[column] = series.fillna(value)
    return result


def handle_outliers(df, column, method="iqr", handling="mark", z_threshold=3.0):
    """异常值处理：标记（新增是否异常列）或替换为非异常值的中位数。"""
    _require_numeric(df, column)
    if method == "iqr":
        mask = analysis.iqr_outlier_mask(df[column])
    elif method == "zscore":
        mask = analysis.zscore_outlier_mask(df[column], z_threshold)
    else:
        raise ProcessingError("异常值检测方法无效，可选：iqr 或 zscore。")
    result = df.copy()
    if handling == "mark":
        result[column + OUTLIER_MARK_SUFFIX] = mask.map({True: "是", False: "否"})
    elif handling == "replace":
        normal_values = result.loc[~mask, column].dropna()
        if normal_values.empty:
            raise ProcessingError("没有非异常值可用于替换。")
        result[column] = result[column].astype(float)
        result.loc[mask, column] = float(normal_values.median())
    else:
        raise ProcessingError("异常值处理方式无效，可选：mark（标记）或 replace（替换）。")
    return result


def normalize_zscore(df, column):
    """Z-score 标准化，结果写入新列 "<字段>_标准化"。"""
    _require_numeric(df, column)
    result = df.copy()
    result[column + ZSCORE_SUFFIX] = analysis.zscore_normalize(result[column])
    return result


# ---------------------------------------------------------------- 格式化

def replace_enum_values(df, column, mapping):
    """枚举值替换：mapping 为 {原值: 新值}，按字符串匹配。"""
    _check_column(df, column)
    result = df.copy()

    def convert(value):
        if pd.isna(value):
            return value
        return mapping.get(_to_text(value), value)

    result[column] = result[column].map(convert)
    return result


def format_numeric_column(df, column, decimal_places=2, percentage=False, scientific=False):
    """数值格式化：小数位、百分比或科学计数法。"""
    _require_numeric(df, column)
    if decimal_places < 0:
        raise ProcessingError("小数位数不能为负数。")
    if percentage and scientific:
        raise ProcessingError("百分比与科学计数法不能同时使用。")
    result = df.copy()
    values = result[column].astype(float)
    if scientific:
        result[column] = values.map(
            lambda v: "" if pd.isna(v) else f"{v:.{decimal_places}e}")
    elif percentage:
        result[column] = values.map(
            lambda v: "" if pd.isna(v) else f"{v * 100:.{decimal_places}f}%")
    else:
        result[column] = values.round(decimal_places)
    return result


def standardize_dates(df, column):
    """日期标准化为 ISO 8601：有时间成分输出 YYYY-MM-DDTHH:MM:SS，否则 YYYY-MM-DD。
    无法解析的值保持原样。
    """
    _check_column(df, column)
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    valid = parsed.dropna()
    has_time = bool((valid.dt.normalize() != valid).any()) if not valid.empty else False
    fmt = "%Y-%m-%dT%H:%M:%S" if has_time else "%Y-%m-%d"
    iso_text = parsed.dt.strftime(fmt)
    result[column] = iso_text.where(parsed.notna(), result[column])
    return result


def process_strings(df, column, mode):
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    _check_column(df, column)
    if mode not in STRING_PROCESSING_MODES:
        raise ProcessingError("字符串处理模式无效。")
    result = df.copy()

    def convert(value):
        if pd.isna(value):
            return value
        text = str(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", text)
        if mode == "filter_special":
            return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff\s]", "", text)
        return text

    result[column] = result[column].map(convert)
    return result


def apply_formatting_rules(df, rule):
    """按格式化规则处理整个 DataFrame（用于导出）。"""
    result = df.copy()
    for column, mapping in rule.enum_mappings.items():
        if column in result.columns:
            result = replace_enum_values(result, column, mapping)
    for column in list(result.columns):
        series = result[column]
        if analysis.is_numerical_column(series):
            result = format_numeric_column(
                result, column, rule.decimal_places, rule.percentage, rule.scientific_notation)
        else:
            kind = infer_data_type(series)
            if kind == DATA_DATE:
                result = standardize_dates(result, column)
            elif kind == DATA_TEXT and rule.string_processing_mode != "none":
                result = process_strings(result, column, rule.string_processing_mode)
    return result


# ---------------------------------------------------------------- 行列转换

def row_to_column(df, key_column, value_columns, delimiter=",", connector="",
                  prefix="", suffix=""):
    """行转列：按关键字段聚合，每个值形如 前缀+值+后缀，
    相邻元素之间以 分隔符+中间连接符 连接。
    """
    _check_column(df, key_column)
    if not value_columns:
        raise ProcessingError("请至少选择一个值字段。")
    for column in value_columns:
        _check_column(df, column)
    if key_column in value_columns:
        raise ProcessingError("关键字段不能同时作为值字段。")
    if delimiter == "":
        raise ProcessingError("分隔符不能为空。")
    joiner = delimiter + connector
    records = []
    for key in df[key_column].drop_duplicates().tolist():
        if pd.isna(key):
            mask = df[key_column].isna()
        else:
            mask = df[key_column] == key
        subset = df.loc[mask]
        record = {key_column: key}
        for column in value_columns:
            items = [f"{prefix}{_to_text(v)}{suffix}"
                     for v in subset[column] if not pd.isna(v)]
            record[column] = joiner.join(items)
        records.append(record)
    return pd.DataFrame(records, columns=[key_column] + list(value_columns))


def column_to_row(df, columns, text_marking=TEXT_MARK_NONE, connector="",
                  prefix="", suffix=""):
    """列转行（逐行模式）：每行将所选字段合并为一个字符串，分隔符始终为逗号。
    每个元素形如 标记(前缀+值+后缀)，相邻元素以 逗号+中间连接符 连接。
    """
    if not columns:
        raise ProcessingError("请至少选择一个字段。")
    for column in columns:
        _check_column(df, column)
    if text_marking not in TEXT_MARKING_MODES:
        raise ProcessingError("文本标记模式无效。")
    joiner = COLUMN_TO_ROW_DELIMITER + connector
    lines = []
    for row in df[list(columns)].itertuples(index=False, name=None):
        items = []
        for value in row:
            text = "" if pd.isna(value) else f"{prefix}{_to_text(value)}{suffix}"
            items.append(_apply_text_marking(text, text_marking))
        lines.append(joiner.join(items))
    return pd.DataFrame({ROW_RESULT_COLUMN: lines})

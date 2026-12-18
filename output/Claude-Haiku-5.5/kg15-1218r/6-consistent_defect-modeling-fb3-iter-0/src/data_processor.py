"""数据格式操作与数据清洗处理。所有函数均返回新的 DataFrame，不修改输入数据。"""

import math
import re
import warnings
from dataclasses import dataclass, field

import pandas as pd

try:
    from .utils import InputError, coerce_numeric, require_numeric
except ImportError:  # 作为顶层模块（src 目录在 sys.path 中）直接导入时
    from utils import InputError, coerce_numeric, require_numeric

DELIMITERS = [(",", "逗号 ,"), (";", "分号 ;"), ("|", "竖线 |"), (" ", "空格"), ("\n", "换行")]
TEXT_MARKS = [("none", "不加引号"), ("single", "单引号 '"), ("double", '双引号 "')]
NUMBER_FORMATS = [("decimal", "小数格式（保留指定小数位）"), ("percent", "百分比"), ("scientific", "科学计数法")]
DATE_FORMATS = [("date", "YYYY-MM-DD"), ("datetime", "YYYY-MM-DDTHH:MM:SS")]
DATE_PATTERNS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
STRING_MODES = [
    ("upper", "转大写"),
    ("lower", "转小写"),
    ("title", "首字母大写"),
    ("remove_spaces", "去除所有空格"),
    ("filter_special", "过滤特殊字符"),
]


@dataclass
class FormattingConfig:
    """已配置的格式化规则，导出时可选择应用。"""
    decimalPlaces: int = 2
    numberFormat: str = "decimal"
    dateFormat: str = "date"
    stringProcessingMode: str = "none"
    numericRules: dict = field(default_factory=dict)   # 字段 -> (小数位, 数值格式)
    dateRules: dict = field(default_factory=dict)      # 字段 -> 日期格式
    stringRules: dict = field(default_factory=dict)    # 字段 -> 字符串处理模式
    mappingRules: dict = field(default_factory=dict)   # 字段 -> 枚举映射


# ---------------------------------------------------------------- 缺失值

def missing_value_statistic(df):
    """按记录维度统计缺失情况（含任一缺失值的记录数及比例）。"""
    total = len(df)
    count = int(df.isna().any(axis=1).sum()) if total else 0
    proportion = count / total if total else 0.0
    return {"missingRecordCount": count, "missingRecordProportion": proportion}


def delete_missing_records(df, columns=None):
    return df.dropna(subset=columns).reset_index(drop=True)


def _mode_value(series):
    """数值序列的众数；若存在并列，返回并列值中的最大值。"""
    non_null = series.dropna()
    if non_null.empty:
        return float("nan")
    counts = non_null.value_counts()
    top = counts.max()
    tied = [value for value, count in counts.items() if count == top]
    return max(tied)


def _fill_with_mode_any(df, column):
    """使用众数填充任意类型字段（分类/文本字段）的缺失值。"""
    modes = df[column].dropna().mode()
    if modes.empty:
        raise InputError("该字段没有可用的众数（可能全部为缺失值）")
    result = df.copy()
    result[column] = df[column].fillna(modes.iloc[0])
    return result


def handle_missing_values_fill(df, column, method):
    """对缺失值进行填充。

    method: "mean" / "median" / "mode"，或自定义数值字符串；
            "delete" 表示删除该字段为缺失的记录。
    mode 同时支持分类（非数值）字段；mean/median/自定义数值仅适用于数值字段。
    """
    if column not in df.columns:
        raise InputError(f"字段不存在：{column}")
    text = str(method).strip()
    if text.lower() == "delete":
        return df.dropna(subset=[column]).reset_index(drop=True)
    key = text.lower()
    if key == "mode" and coerce_numeric(df[column]) is None:
        return _fill_with_mode_any(df, column)
    numeric = require_numeric(df, column)
    if key == "mean":
        fill_value = numeric.mean()
    elif key == "median":
        fill_value = numeric.median()
    elif key == "mode":
        fill_value = _mode_value(numeric)
    else:
        try:
            fill_value = float(text)
        except ValueError as exc:
            raise InputError("填充方式应为 mean、median、mode、delete 或具体数值") from exc
    if pd.isna(fill_value) or not math.isfinite(float(fill_value)):
        raise InputError("无法计算填充值（该字段可能全部为缺失值）")
    result = df.copy()
    filled = numeric.fillna(float(fill_value))
    if key == "mode" and float(fill_value).is_integer() and filled.notna().all():
        filled = filled.astype("int64")
    result[column] = filled
    return result


# ---------------------------------------------------------------- Z-score

def zscore_normalize(df, column, threshold):
    """Z-score 标准化：新增标准化列，并按阈值标记 |z| 超过阈值的记录。"""
    numeric = require_numeric(df, column)
    if threshold <= 0:
        raise InputError("Z-score 阈值必须大于 0")
    mean = numeric.mean()
    std = numeric.std(ddof=0)
    if pd.isna(std) or std == 0:
        raise InputError("该字段标准差为 0 或数据不足，无法进行 Z-score 标准化")
    z_values = (numeric - mean) / std
    result = df.copy()
    result[f"{column}_zscore"] = z_values.round(6)
    result[f"{column}_zscore_outlier"] = (z_values.abs() > threshold).fillna(False).astype(bool)
    return result


# ---------------------------------------------------------------- 格式化

def format_numeric(df, column, decimal_places, number_format):
    numeric = require_numeric(df, column)
    if not 0 <= decimal_places <= 15:
        raise InputError("小数位数应在 0 到 15 之间")
    result = df.copy()
    if number_format == "decimal":
        result[column] = numeric.round(decimal_places)
    elif number_format == "percent":
        result[column] = numeric.map(
            lambda v: None if pd.isna(v) else f"{v * 100:.{decimal_places}f}%")
    elif number_format == "scientific":
        result[column] = numeric.map(
            lambda v: None if pd.isna(v) else f"{v:.{decimal_places}e}")
    else:
        raise InputError("不支持的数值格式")
    return result


def standardize_dates(df, column, date_format="date"):
    """将日期字段统一为 ISO 8601 格式（仅支持 date / datetime 两种输出）。"""
    if column not in df.columns:
        raise InputError(f"字段不存在：{column}")
    if date_format not in DATE_PATTERNS:
        raise InputError("日期格式仅支持 ISO 8601 的 date 或 datetime 两种")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    if parsed.notna().sum() == 0 and df[column].notna().sum() > 0:
        raise InputError(f"字段「{column}」无法识别为日期")
    result = df.copy()
    text = parsed.dt.strftime(DATE_PATTERNS[date_format])
    result[column] = text.where(parsed.notna(), None)
    return result


def process_strings(df, column, mode):
    transforms = {
        "upper": lambda s: s.upper(),
        "lower": lambda s: s.lower(),
        "title": lambda s: s.title(),
        "remove_spaces": lambda s: re.sub(r"\s+", "", s),
        "filter_special": lambda s: re.sub(r"[^\w\s]", "", s),
    }
    if mode not in transforms:
        raise InputError("不支持的字符串处理方式")
    if column not in df.columns:
        raise InputError(f"字段不存在：{column}")
    func = transforms[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: func(v) if isinstance(v, str) else v)
    return result


def parse_mapping_text(text):
    """解析用户输入的映射规则，格式为 key=value，多组之间用逗号或分号分隔。"""
    mapping = {}
    for item in re.split(r"[,，;；\n]+", text):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise InputError(f"映射规则格式错误：「{item}」，应为 key=value 形式")
        key, value = (part.strip() for part in item.split("=", 1))
        if not key:
            raise InputError(f"映射规则缺少源值：「{item}」")
        mapping[key] = value
    if not mapping:
        raise InputError("映射规则不能为空")
    return mapping


def _value_key(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def replace_enumerated_values(df, column, mapping):
    if column not in df.columns:
        raise InputError(f"字段不存在：{column}")
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else mapping.get(_value_key(v), v))
    return result


# ---------------------------------------------------------------- 行列转换

def _to_text(value):
    if isinstance(value, str):
        return value
    if pd.isna(value):
        return ""
    return _value_key(value)


def _wrap(text, prefix, suffix, mark="none"):
    quotes = {"none": "", "single": "'", "double": '"'}
    if mark not in quotes:
        raise InputError("文本标记方式无效")
    quote = quotes[mark]
    return f"{quote}{prefix}{text}{suffix}{quote}"


def row_to_column(df, key_column, value_column, delimiter, connector="", prefix="", suffix=""):
    """行转列：按关键字段聚合，同一关键字段下的值合并到一个单元格。"""
    for column in (key_column, value_column):
        if column not in df.columns:
            raise InputError(f"字段不存在：{column}")
    if key_column == value_column:
        raise InputError("关键字段与值字段不能相同")
    sep = connector + delimiter
    data = df[[key_column, value_column]].dropna(subset=[key_column, value_column])
    if data.empty:
        raise InputError("没有可用于转换的数据")
    grouped = data.groupby(key_column, sort=False)[value_column].apply(
        lambda s: sep.join(_wrap(_to_text(v), prefix, suffix) for v in s))
    return grouped.reset_index()


def column_to_row(df, columns, connector="", prefix="", suffix="", text_mark="none"):
    """列转行（逐行模式）：每行的多个字段合并为一个字符串，分隔符固定为逗号。"""
    if not columns:
        raise InputError("请至少选择一个字段")
    for column in columns:
        if column not in df.columns:
            raise InputError(f"字段不存在：{column}")
    sep = connector + ","
    rows = []
    for values in df[columns].itertuples(index=False, name=None):
        rows.append(sep.join(_wrap(_to_text(v), prefix, suffix, text_mark) for v in values))
    return pd.DataFrame({"合并结果": rows})


# ---------------------------------------------------------------- 应用格式化规则

def apply_formatting(df, config):
    """按 FormattingConfig 中记录的规则处理 DataFrame；无法处理的字段将被跳过。"""
    result = df.copy()
    for column, mapping in config.mappingRules.items():
        if column in result.columns:
            result = replace_enumerated_values(result, column, mapping)
    for column, mode in config.stringRules.items():
        if column in result.columns:
            try:
                result = process_strings(result, column, mode)
            except (ValueError, TypeError):
                continue
    for column, (places, number_format) in config.numericRules.items():
        if column in result.columns:
            try:
                result = format_numeric(result, column, places, number_format)
            except (ValueError, TypeError):
                continue
    for column, date_format in config.dateRules.items():
        if column in result.columns:
            try:
                result = standardize_dates(result, column, date_format)
            except (ValueError, TypeError):
                continue
    return result

"""数据格式操作、缺失值处理、异常值处理、标准化与行列转换等数据处理功能。"""
import os
import re
import warnings
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

import numpy as np
import pandas as pd

import analysis
from data_loader import infer_data_type

FILL_STATISTICS = ("mean", "median", "mode")
FILL_PROPAGATION = ("ffill", "bfill")
NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "remove_special")
OUTLIER_HANDLINGS = ("mark", "replace_bound", "replace_median", "replace_nan", "remove")
TEXT_MARKS = {"single": "'", "double": '"', "none": ""}
TRANSFORM_MODES = ("row_to_column", "column_to_row")


@dataclass
class TransformationConfig:
    """行列转换配置。"""
    mode: str = "row_to_column"
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_mark_mode: str = "none"
    key_column: Optional[str] = None
    value_column: Optional[str] = None


@dataclass
class FormattingRule:
    """格式化规则，可用于数据格式操作或导出时应用。"""
    decimal_places: Optional[int] = None
    number_format: Optional[str] = None
    date_format: Optional[str] = None
    string_mode: Optional[str] = None
    mapping: Optional[dict] = None
    mapping_column: Optional[str] = None
    target_columns: Optional[list] = field(default=None)


def check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def require_numeric(df, column):
    check_column(df, column)
    series = df[column]
    if not pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


# ---------------------------------------------------------------- 缺失值处理

def handle_missing_values_fill(df, column, method):
    """使用指定方法填充缺失值并返回新的 DataFrame。

    method 可取：mean（均值）、median（中位数）、mode（众数）、
    ffill（前向填充）、bfill（后向填充）；其他任意文本视为自定义常量。
    """
    check_column(df, column)
    method = str(method).strip()
    if method == "":
        raise ValueError("填充方法不能为空。")
    result = df.copy()
    series = result[column]
    key = method.lower()
    if key in ("mean", "median"):
        if not pd.api.types.is_numeric_dtype(series):
            raise ValueError(f"字段 '{column}' 不是数值型，无法使用 {method} 填充。")
        value = series.mean() if key == "mean" else series.median()
        result[column] = series.fillna(value)
    elif key == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError(f"字段 '{column}' 没有有效众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif key == "ffill":
        result[column] = series.ffill()
    elif key == "bfill":
        result[column] = series.bfill()
    else:
        if pd.api.types.is_numeric_dtype(series):
            try:
                value = float(method)
            except ValueError as exc:
                raise ValueError(f"数值字段 '{column}' 的填充值必须为数字。") from exc
        else:
            value = method
        result[column] = series.fillna(value)
    return result


def missing_statistics(df):
    """缺失值统计：返回 (按字段统计表, 按记录统计字典)。"""
    total = len(df)
    missing = df.isna().sum()
    denominator = max(total, 1)
    field_table = pd.DataFrame({
        "字段名": list(df.columns),
        "缺失数量": [int(v) for v in missing.values],
        "缺失率": [float(v) / denominator for v in missing.values],
    })
    row_missing = df.isna().sum(axis=1)
    record_stats = {
        "记录总数": int(total),
        "含缺失值记录数": int((row_missing > 0).sum()),
        "含缺失值记录比例": float((row_missing > 0).sum()) / denominator,
        "完全缺失记录数": int((row_missing == df.shape[1]).sum()),
    }
    return field_table, record_stats


def delete_missing_records(df, columns=None):
    """删除含缺失值的记录，columns 为空时检查全部字段。"""
    if columns:
        for col in columns:
            check_column(df, col)
    return df.dropna(subset=list(columns) if columns else None).reset_index(drop=True)


def drop_fields_by_missing_rate(df, threshold):
    """删除缺失率超过阈值的字段，返回 (新 DataFrame, 被删除字段列表)。"""
    if not 0 <= threshold <= 1:
        raise ValueError("缺失率阈值必须在 0 到 1 之间。")
    ratios = df.isna().mean()
    dropped = [c for c in df.columns if ratios[c] > threshold]
    kept = [c for c in df.columns if c not in dropped]
    return df[kept].copy(), dropped


# ---------------------------------------------------------------- 异常值与标准化

def handle_outliers(df, column, handling="mark"):
    """按 IQR 规则处理异常值，返回 (新 DataFrame, 异常值数量)。"""
    require_numeric(df, column)
    if handling not in OUTLIER_HANDLINGS:
        raise ValueError("异常值处理方式无效。")
    lower, upper, _, _ = analysis.iqr_bounds(df[column])
    series = df[column]
    mask = (series < lower) | (series > upper)
    count = int(mask.sum())
    result = df.copy()
    if handling == "mark":
        result[f"{column}_异常标记"] = np.where(mask, "异常", "正常")
    elif handling == "replace_bound":
        result[column] = result[column].astype(float)
        result.loc[series < lower, column] = lower
        result.loc[series > upper, column] = upper
    elif handling == "replace_median":
        median = float(series[~mask].median())
        result[column] = result[column].astype(float)
        result.loc[mask, column] = median
    elif handling == "replace_nan":
        result[column] = result[column].astype(float)
        result.loc[mask, column] = np.nan
    elif handling == "remove":
        result = result.loc[~mask].reset_index(drop=True)
    return result, count


def zscore_normalize(df, column, new_column=None):
    """Z-score 标准化，新增标准化列。返回 (新 DataFrame, {"mean": 均值, "std": 标准差})。"""
    require_numeric(df, column)
    values = df[column].astype(float)
    mean = float(values.mean())
    std = float(values.std(ddof=1))
    if pd.isna(std) or std == 0:
        raise ValueError("标准差为 0 或数据不足，无法进行 Z-score 标准化。")
    result = df.copy()
    name = new_column or f"{column}_zscore"
    result[name] = (values - mean) / std
    return result, {"mean": mean, "std": std}


# ---------------------------------------------------------------- 格式化

def format_numeric(df, column, decimal_places, number_format):
    """数值格式化：decimal（保留小数）、percent（百分比）、scientific（科学计数法）。"""
    require_numeric(df, column)
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数值格式必须为 decimal、percent 或 scientific。")
    if not isinstance(decimal_places, int) or decimal_places < 0:
        raise ValueError("小数位数必须为非负整数。")
    result = df.copy()
    series = result[column]
    if number_format == "decimal":
        result[column] = series.round(decimal_places)
    elif number_format == "percent":
        result[column] = series.map(
            lambda v: v if pd.isna(v) else f"{v * 100:.{decimal_places}f}%")
    else:
        result[column] = series.map(
            lambda v: v if pd.isna(v) else f"{v:.{decimal_places}e}")
    return result


def standardize_dates(df, column, date_format):
    """日期标准化：统一为指定格式，无法解析的值保持原样。"""
    check_column(df, column)
    try:
        datetime(2000, 1, 2, 3, 4, 5).strftime(date_format)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"无效的日期格式：{date_format}") from exc
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    result[column] = formatted.where(parsed.notna(), df[column])
    return result


def process_strings(df, column, mode):
    """字符串处理：大小写转换、空格处理、特殊字符过滤。"""
    check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式无效。")

    def _convert(value):
        if not isinstance(value, str):
            return value
        if mode == "upper":
            return value.upper()
        if mode == "lower":
            return value.lower()
        if mode == "title":
            return value.title()
        if mode == "trim":
            return value.strip()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", value)
        return re.sub(r"[^\w\s]|_", "", value)

    result = df.copy()
    result[column] = df[column].map(_convert)
    return result


def load_mapping_file(path):
    """读取映射表（第一行为表头，前两列分别为原值与新值），返回字典。"""
    path = os.path.abspath(os.path.expanduser(str(path).strip().strip('"')))
    if not os.path.isfile(path):
        raise ValueError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, header=0, dtype=str)
    elif ext == ".csv":
        try:
            table = pd.read_csv(path, header=0, dtype=str, encoding="utf-8-sig")
        except UnicodeDecodeError:
            table = pd.read_csv(path, header=0, dtype=str, encoding="gbk")
    else:
        raise ValueError("映射表仅支持 .xlsx、.xls 或 .csv 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    table = table.iloc[:, :2].dropna(subset=[table.columns[0]])
    mapping = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise ValueError("映射表中没有有效条目。")
    return mapping


def replace_by_mapping(df, column, mapping):
    """枚举值替换：按映射表将字段中的原值替换为新值。"""
    check_column(df, column)
    result = df.copy()

    def _replace(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value), value)

    result[column] = df[column].map(_replace)
    return result


def apply_formatting_rule(df, rule, columns=None):
    """按格式化规则批量处理字段，返回新的 DataFrame。"""
    result = df.copy()
    targets = columns or rule.target_columns or list(result.columns)
    for col in targets:
        if col not in result.columns:
            continue
        dtype = infer_data_type(result[col])
        if dtype == "numerical" and (rule.number_format or rule.decimal_places is not None):
            result = format_numeric(result, col,
                                    rule.decimal_places if rule.decimal_places is not None else 2,
                                    rule.number_format or "decimal")
        elif dtype == "date" and rule.date_format:
            result = standardize_dates(result, col, rule.date_format)
        elif dtype == "categorical" and rule.string_mode:
            result = process_strings(result, col, rule.string_mode)
    if rule.mapping and rule.mapping_column and rule.mapping_column in result.columns:
        result = replace_by_mapping(result, rule.mapping_column, rule.mapping)
    return result


# ---------------------------------------------------------------- 行列转换

def row_to_column(df, config):
    """行转列：按关键字段聚合，每个关键字段输出一行“关键字段+连接符+合并值”。"""
    key, value = config.key_column, config.value_column
    if not key or not value:
        raise ValueError("必须指定关键字段和值字段。")
    check_column(df, key)
    check_column(df, value)
    if key == value:
        raise ValueError("关键字段与值字段不能相同。")
    work = df[[key, value]].dropna(subset=[key, value])
    rows = []
    for key_value, group in work.groupby(key, sort=False):
        items = [f"{config.prefix}{v}{config.suffix}" for v in group[value].astype(str)]
        joined = config.delimiter.join(items)
        rows.append({"结果": f"{key_value}{config.connector}{joined}"})
    if not rows:
        raise ValueError("没有可转换的数据。")
    return pd.DataFrame(rows, columns=["结果"])


def column_to_row(df, columns, config):
    """列转行（逐行模式）：每条记录生成一行文本，字段值按分隔符拼接并可加文本标记。"""
    if not columns:
        raise ValueError("请至少选择一个转换字段。")
    for col in columns:
        check_column(df, col)
    if config.text_mark_mode not in TEXT_MARKS:
        raise ValueError("文本标记方式无效。")
    mark = TEXT_MARKS[config.text_mark_mode]
    rows = []
    for _, record in df[list(columns)].iterrows():
        items = []
        for col in columns:
            val = record[col]
            if pd.isna(val):
                continue
            text = f"{mark}{config.prefix}{val}{config.suffix}{mark}"
            if config.connector:
                text = f"{col}{config.connector}{text}"
            items.append(text)
        rows.append({"结果": config.delimiter.join(items)})
    if not rows:
        raise ValueError("没有可转换的数据。")
    return pd.DataFrame(rows, columns=["结果"])

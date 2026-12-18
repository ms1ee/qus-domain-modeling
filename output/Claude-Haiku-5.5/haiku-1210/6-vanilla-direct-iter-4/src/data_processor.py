"""数据格式操作与数据清洗处理模块。所有函数均返回新的 DataFrame，不修改原数据。"""
import os
import re
import warnings

import pandas as pd

from . import analysis

DELIMITER_CANDIDATES = [",", ";", " ", "\t"]
QUOTE_MARKS = {"none": "", "single": "'", "double": '"'}
NUMBER_FORMAT_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "remove_spaces", "trim", "filter_special")
OUTLIER_ACTIONS = ("mark", "clip", "median", "missing")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _is_numeric(series):
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _key_str(value):
    """将映射键统一为字符串（整数型浮点数去掉小数部分）。"""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


# ---------------------------------------------------------------- 缺失值处理

def handle_missing_values_fill(df, column, method):
    """使用 均值 / 中位数 / 众数 / 自定义值 填充缺失值，返回填充后的 DataFrame。

    method: 'mean'、'median'、'mode'，其它字符串或数值视为自定义填充值。
    """
    _check_column(df, column)
    if method is None:
        raise ValueError("请指定填充方法。")
    series = df[column]
    result = df.copy()
    key = str(method).strip().lower()
    if key in ("mean", "median"):
        if not _is_numeric(series):
            raise ValueError("均值/中位数填充仅适用于数值字段。")
        value = series.mean() if key == "mean" else series.median()
    elif key == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用的众数（全部为缺失值）。")
        value = modes.iloc[0]
    else:
        value = method
        if _is_numeric(series):
            try:
                value = float(method)
            except (TypeError, ValueError):
                raise ValueError("数值字段的自定义填充值必须为数字。")
    if key in ("mean", "median", "mode") and pd.isna(value):
        raise ValueError("该字段无有效数据，无法计算填充值。")
    result[column] = series.fillna(value)
    return result


def delete_missing_rows(df, columns=None):
    """删除含缺失值的记录；columns 为 None 时检查全部字段。"""
    if columns is not None:
        for col in columns:
            _check_column(df, col)
    return df.dropna(subset=columns).reset_index(drop=True)


# ---------------------------------------------------------------- 数据格式化

def replace_enum_values(df, column, mapping):
    """枚举值替换：依据 {原值: 新值} 映射表替换字段中的值。"""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射表为空。")
    normalized = {_key_str(k): v for k, v in mapping.items()}
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else normalized.get(_key_str(v), v)
    )
    return result


def load_mapping_file(path):
    """读取映射表文件（第一行为表头，第一列原值，第二列新值），返回字典。"""
    if not path or not os.path.isfile(path):
        raise ValueError("映射文件不存在，请检查路径。")
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext in (".xlsx", ".xls"):
            table = pd.read_excel(path)
        elif ext == ".csv":
            table = pd.read_csv(path, encoding="utf-8-sig")
        else:
            raise ValueError("映射文件仅支持 .xlsx、.xls 或 .csv 格式。")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"无法读取映射文件：{exc}")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、新值）。")
    mapping = {}
    for old, new in table.iloc[:, :2].itertuples(index=False):
        if pd.isna(old):
            continue
        mapping[_key_str(old)] = new
    if not mapping:
        raise ValueError("映射文件中没有有效的映射规则。")
    return mapping


def format_numeric(df, column, mode="decimal", decimals=2):
    """数值格式化：decimal（小数位）、percent（百分比字符串）、scientific（科学计数法字符串）。"""
    _check_column(df, column)
    if mode not in NUMBER_FORMAT_MODES:
        raise ValueError("数值格式化方式无效。")
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为非负整数。")
    values = pd.to_numeric(df[column], errors="coerce")
    result = df.copy()
    if mode == "decimal":
        result[column] = values.round(decimals)
    elif mode == "percent":
        result[column] = values.map(lambda v: f"{v * 100:.{decimals}f}%" if pd.notna(v) else v)
    else:
        result[column] = values.map(lambda v: f"{v:.{decimals}e}" if pd.notna(v) else v)
    return result


def standardize_dates(df, column, date_format="%Y-%m-%d"):
    """日期标准化：统一输出为指定格式（默认 ISO 8601 的 YYYY-MM-DD）。无法解析的值保持原样。"""
    _check_column(df, column)
    if not date_format:
        raise ValueError("日期格式不能为空。")
    original = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), original.astype(object))
    return result


def _transform_text(value, mode):
    if not isinstance(value, str):
        return value
    if mode == "upper":
        return value.upper()
    if mode == "lower":
        return value.lower()
    if mode == "title":
        return value.title()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", value)
    if mode == "trim":
        return " ".join(value.split())
    if mode == "filter_special":
        return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff\s]", "", value)
    return value


def process_strings(df, column, mode):
    """字符串处理：upper/lower/title 大小写转换，remove_spaces 去除空格，
    trim 去首尾并合并空格，filter_special 过滤特殊字符。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效。")
    result = df.copy()
    result[column] = df[column].map(lambda v: _transform_text(v, mode))
    return result


# ---------------------------------------------------------------- 行列转换

def rows_to_columns(df, key_column, value_column, mode="wide", connector=",", prefix="", suffix=""):
    """行转列。

    mode='wide'：同一键的多个值横向展开为 value_1, value_2, ... 列；
    mode='join'：同一键的值按 connector 拼接为一个字段。
    prefix / suffix 会添加到每个值的前后。
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("键字段与值字段不能相同。")
    if mode not in ("wide", "join"):
        raise ValueError("行转列模式仅支持 wide 或 join。")
    data = df[[key_column, value_column]].dropna(subset=[key_column, value_column]).copy()
    if data.empty:
        raise ValueError("没有可用于转换的数据。")
    data[value_column] = data[value_column].map(lambda v: f"{prefix}{v}{suffix}")
    if mode == "join":
        joined = data.groupby(key_column, sort=False)[value_column].agg(
            lambda s: connector.join(s.astype(str))
        )
        return joined.reset_index()
    data["_序号"] = data.groupby(key_column, sort=False).cumcount() + 1
    wide = data.pivot(index=key_column, columns="_序号", values=value_column)
    wide.columns = [f"{value_column}_{int(c)}" for c in wide.columns]
    return wide.reset_index()


def detect_delimiter(series):
    """自动识别最常见的分隔符（逗号、分号、空格、Tab），默认返回逗号。"""
    texts = series.dropna().astype(str)
    best, best_count = ",", 0
    for delim in DELIMITER_CANDIDATES:
        count = int(texts.map(lambda t: t.count(delim)).sum())
        if count > best_count:
            best, best_count = delim, count
    return best


def columns_to_rows(df, column, delimiter="auto", quote="none"):
    """列转行（逐行模式）：按分隔符拆分字段内容并展开为多行。

    delimiter='auto' 时自动识别分隔符；quote 可为 'none'、'single'、'double'。
    """
    _check_column(df, column)
    if quote not in QUOTE_MARKS:
        raise ValueError("文本标记方式无效。")
    if delimiter == "auto":
        delimiter = detect_delimiter(df[column])
    if delimiter == "":
        raise ValueError("分隔符不能为空。")
    mark = QUOTE_MARKS[quote]

    def split_cell(value):
        if pd.isna(value):
            return []
        text = str(value)
        if delimiter == " ":
            parts = text.split()
        else:
            parts = re.split(re.escape(delimiter), text)
        items = [p.strip() for p in parts if p.strip()]
        return [f"{mark}{p}{mark}" for p in items]

    result = df.copy()
    result[column] = df[column].map(split_cell)
    result = result.explode(column)
    result = result.dropna(subset=[column]).reset_index(drop=True)
    return result


# ---------------------------------------------------------------- 异常值与标准化

def zscore_normalize(df, column, new_column=None):
    """Z-score 标准化：(x - mean) / std，结果写入新字段。"""
    _check_column(df, column)
    values = analysis.to_numeric_series(df, column)
    mean = values.mean()
    std = values.std()
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为0或数据不足，无法进行Z-score标准化。")
    result = df.copy()
    target = new_column or f"{column}_zscore"
    result[target] = (values - mean) / std
    return result


def handle_outliers(df, column, method="iqr", action="mark", threshold=3.0, factor=1.5):
    """异常值处理。

    method: 'iqr' 或 'zscore'（zscore 使用 threshold）。
    action: 'mark' 新增异常标记字段；'clip' 截断至边界；
            'median' 替换为中位数；'missing' 置为缺失值。
    """
    _check_column(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式无效。")
    values = analysis.to_numeric_series(df, column)
    if method == "iqr":
        lower, upper = analysis.iqr_bounds(values, factor)
    elif method == "zscore":
        if threshold <= 0:
            raise ValueError("Z-score阈值必须大于0。")
        lower, upper = analysis.zscore_bounds(values, threshold)
    else:
        raise ValueError("异常值检测方法仅支持 iqr 或 zscore。")
    mask = (values < lower) | (values > upper)
    result = df.copy()
    if action == "mark":
        result[f"{column}_异常标记"] = mask
    elif action == "clip":
        result[column] = values.clip(lower, upper)
    elif action == "median":
        result[column] = values.mask(mask, values.median())
    else:
        result[column] = values.mask(mask)
    return result

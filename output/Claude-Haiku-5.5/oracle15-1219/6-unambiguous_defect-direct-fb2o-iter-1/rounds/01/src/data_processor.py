"""数据格式化与内容清洗模块。"""
import os
import re
import warnings

import pandas as pd

try:
    from . import analysis
except ImportError:  # 允许以顶层模块方式导入（src 目录位于 sys.path 中）
    import analysis

FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
NUMBER_FORMAT_MODES = ("fixed", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
OUTLIER_ACTIONS = ("mark", "remove", "replace_bound", "replace_median")
_SPECIAL_CHARS = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff]")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}。")


# ---------------------------------------------------------------- 缺失值

def missing_value_stats(df):
    """返回 (字段维度缺失统计表, 记录维度缺失统计表)。"""
    total_rows = len(df)
    field_df = pd.DataFrame({
        "字段": [str(c) for c in df.columns],
        "缺失数": [int(df[c].isna().sum()) for c in df.columns],
    })
    field_df["缺失比例"] = field_df["缺失数"] / total_rows if total_rows else 0.0

    missing_per_row = df.isna().sum(axis=1)
    counts = missing_per_row.value_counts().sort_index()
    record_df = pd.DataFrame({
        "缺失字段数": [int(i) for i in counts.index],
        "记录数": [int(v) for v in counts.values],
    })
    record_df["比例"] = record_df["记录数"] / total_rows if total_rows else 0.0
    return field_df, record_df


def drop_missing_values(df, subset=None):
    """删除含缺失值的记录；subset 为空时检查全部字段。"""
    if subset:
        for col in subset:
            _check_column(df, col)
    return df.dropna(subset=subset).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """使用指定方法填充字段缺失值，返回新的 DataFrame。

    method 取值：mean（均值）、median（中位数）、mode（众数）、
    zero（零值）、ffill（前向填充）、bfill（后向填充）。
    """
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}，可选值为 {', '.join(FILL_METHODS)}。")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median", "zero"):
        if not pd.api.types.is_numeric_dtype(series):
            raise ValueError(f"字段 {column} 不是数值型，无法使用 {method} 填充。")
        if method == "mean":
            fill_value = series.mean()
        elif method == "median":
            fill_value = series.median()
        else:
            fill_value = 0
        if pd.isna(fill_value):
            raise ValueError("该字段没有有效数值，无法计算填充值。")
        result[column] = series.fillna(fill_value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    else:
        result[column] = series.bfill()
    return result


# ---------------------------------------------------------------- 格式化

def load_mapping_file(path):
    """读取枚举映射表（第一列为原值，第二列为新值），返回字典。"""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在：{path}。")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        frame = pd.read_excel(path, dtype=object)
    elif ext == ".csv":
        frame = pd.read_csv(path, dtype=object, encoding="utf-8-sig")
    else:
        raise ValueError("映射表仅支持 .xlsx、.xls 或 .csv 格式。")
    if frame.shape[1] < 2:
        raise ValueError("映射表至少需要两列：第一列为原值，第二列为新值。")
    mapping = {}
    for key, value in zip(frame.iloc[:, 0], frame.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = value
    if not mapping:
        raise ValueError("映射表中没有有效的映射记录。")
    return mapping


def _lookup(value, mapping):
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return value
    if isinstance(value, float) and value.is_integer():
        candidates = [value, str(int(value)), str(value)]
    else:
        candidates = [value, str(value).strip()]
    for key in candidates:
        try:
            if key in mapping:
                return mapping[key]
        except TypeError:
            continue
    return value


def replace_enum_values(df, column, mapping):
    """按映射表替换枚举值。"""
    _check_column(df, column)
    result = df.copy()
    result[column] = result[column].map(lambda v: _lookup(v, mapping))
    return result


def format_numeric(df, column, mode="fixed", decimals=2):
    """数值格式化：fixed（定点小数）、percent（百分比）、scientific（科学计数法）。"""
    _check_column(df, column)
    if mode not in NUMBER_FORMAT_MODES:
        raise ValueError(f"不支持的数值格式：{mode}。")
    if not isinstance(decimals, int) or not 0 <= decimals <= 15:
        raise ValueError("小数位数必须为 0 到 15 之间的整数。")
    original = df[column]
    values = pd.to_numeric(original, errors="coerce")
    if values.notna().sum() < original.notna().sum():
        raise ValueError(f"字段 {column} 包含非数值内容，无法进行数值格式化。")
    result = df.copy()
    if mode == "fixed":
        result[column] = values.round(decimals)
    elif mode == "percent":
        result[column] = values.map(
            lambda v: v if pd.isna(v) else f"{v * 100:.{decimals}f}%")
    else:
        result[column] = values.map(
            lambda v: v if pd.isna(v) else f"{v:.{decimals}e}")
    return result


def validate_date_format(fmt):
    """校验日期格式字符串，非法时抛出 ValueError。"""
    if not fmt or not str(fmt).strip():
        raise ValueError("日期格式不能为空。")
    try:
        pd.Timestamp(2000, 1, 2).strftime(fmt)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"无效的日期格式：{fmt}。") from exc
    return fmt


def standardize_dates(df, column, fmt="%Y-%m-%d"):
    """日期标准化。fmt 为 'iso' 时使用 ISO 8601 格式（YYYY-MM-DD）。"""
    _check_column(df, column)
    if str(fmt).lower() in ("iso", "iso8601"):
        fmt = "%Y-%m-%d"
    validate_date_format(fmt)
    series = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    mask = parsed.notna()
    result = df.copy()
    out = series.astype(object).copy()
    if mask.any():
        out[mask] = parsed[mask].dt.strftime(fmt)
    result[column] = out
    return result


def process_strings(df, column, mode):
    """字符串处理：upper、lower、title、strip、remove_spaces、filter_special。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理模式：{mode}。")
    series = df[column]
    mask = series.notna()
    text = series[mask].astype(str)
    if mode == "upper":
        new = text.str.upper()
    elif mode == "lower":
        new = text.str.lower()
    elif mode == "title":
        new = text.str.title()
    elif mode == "strip":
        new = text.str.strip()
    elif mode == "remove_spaces":
        new = text.str.replace(r"\s+", "", regex=True)
    else:
        new = text.map(lambda t: _SPECIAL_CHARS.sub("", t))
    result = df.copy()
    out = series.astype(object).copy()
    if mask.any():
        out[mask] = new
    result[column] = out
    return result


def apply_format_rules(df, rules):
    """依次应用已配置的格式规则，返回新的 DataFrame（不修改原数据）。"""
    result = df.copy()
    for rule in rules:
        kind = rule.get("type")
        column = rule.get("column")
        if kind == "enum":
            result = replace_enum_values(result, column, rule["mapping"])
        elif kind == "number":
            result = format_numeric(result, column, rule.get("mode", "fixed"),
                                    rule.get("decimals", 2))
        elif kind == "date":
            result = standardize_dates(result, column, rule.get("format", "%Y-%m-%d"))
        elif kind == "string":
            result = process_strings(result, column, rule.get("mode", "strip"))
        else:
            raise ValueError(f"未知的格式规则类型：{kind}。")
    return result


# ---------------------------------------------------------------- 异常值

def add_zscore_column(df, column):
    """新增 Z-score 标准化列（列名为 {字段}_zscore）。"""
    _check_column(df, column)
    z = analysis.zscore_normalize(df, column)
    result = df.copy()
    result[f"{column}_zscore"] = z.to_numpy()
    return result


def handle_outliers(df, column, method="iqr", action="mark", threshold=analysis.DEFAULT_Z_THRESHOLD):
    """异常值处理。

    action：mark（新增异常标记列）、remove（删除异常记录）、
    replace_bound（截断到边界值）、replace_median（替换为非异常值中位数）。
    """
    _check_column(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}。")
    mask = analysis.outlier_mask(df, column, method, threshold)
    result = df.copy()
    if action == "mark":
        result[f"{column}_异常标记"] = mask.to_numpy()
        return result
    if action == "remove":
        return result.loc[~mask.to_numpy()].reset_index(drop=True)
    values = analysis.numeric_values(df, column)
    if action == "replace_bound":
        lower, upper = analysis.get_outlier_bounds(df, column, method, threshold)
        result[column] = values.clip(lower, upper).to_numpy()
    else:
        normal = values[~mask.to_numpy()]
        if normal.empty:
            raise ValueError("没有非异常值，无法计算替换中位数。")
        median = normal.median()
        result[column] = values.where(~mask.to_numpy(), median).to_numpy()
    return result

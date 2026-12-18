"""数据格式操作与数据内容清洗模块：行列转换、枚举替换、数值/日期/字符串格式化、缺失值与异常值处理。"""
import re

import numpy as np
import pandas as pd

from analysis import ensure_numeric, iqr_bounds

QUOTE_MARKS = {"single": "'", "double": '"', "none": ""}
NUMBER_MODE_LABELS = {"decimal": "小数位保留", "percent": "百分比", "scientific": "科学计数法"}
DATE_PRECISION_LABELS = {"date": "YYYY-MM-DD", "datetime": "YYYY-MM-DDTHH:MM:SS"}
STRING_MODE_LABELS = {
    "upper": "转为大写",
    "lower": "转为小写",
    "capitalize": "首字母大写",
    "strip": "去除首尾空格",
    "remove_spaces": "去除所有空格",
    "filter_special": "过滤特殊字符",
}
OUTLIER_ACTION_LABELS = {
    "mark": "标记异常值",
    "median": "用中位数替换",
    "clip": "截断至IQR边界",
    "missing": "替换为缺失值",
}
FILL_METHOD_LABELS = {"mean": "均值", "median": "中位数", "mode": "众数"}


def _is_missing(value):
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _to_text(value):
    if _is_missing(value):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _check_columns(df, columns):
    if not columns:
        raise ValueError("请至少选择一个字段。")
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise KeyError(f"字段不存在：{', '.join(map(str, missing))}")


# ---------------------------------------------------------------- 行列转换

def row_to_column(df, key_columns, value_columns, delimiter=",", connector=" ", prefix="", suffix=""):
    """
    行转列（分组聚合）：按关键字段分组；每条记录中多个值字段之间用 connector 连接；
    同组各记录结果之间用 delimiter 分隔。每个值的前后分别加上 prefix 与 suffix。
    """
    _check_columns(df, list(key_columns) + list(value_columns))
    if set(key_columns) & set(value_columns):
        raise ValueError("关键字段与值字段不能重复选择。")
    work = df[list(key_columns) + list(value_columns)].copy()
    items = []
    for _, row in work.iterrows():
        items.append(connector.join(f"{prefix}{_to_text(row[c])}{suffix}" for c in value_columns))
    work["__item__"] = items
    result = (
        work.groupby(list(key_columns), sort=False, dropna=False)["__item__"]
        .agg(lambda s: delimiter.join(s))
        .reset_index()
        .rename(columns={"__item__": "合并结果"})
    )
    return result


def column_to_row(df, columns, quote="none", prefix="", suffix=""):
    """
    列转行（逐行模式）：每条记录的所选字段值逐个加前后缀与文本标记后，固定以英文逗号连接成一行。
    quote: single（单引号）、double（双引号）或 none（不加标记）。
    """
    _check_columns(df, columns)
    if quote not in QUOTE_MARKS:
        raise ValueError("文本标记方式必须为 single、double 或 none。")
    mark = QUOTE_MARKS[quote]
    results = []
    for _, row in df[list(columns)].iterrows():
        items = [f"{mark}{prefix}{_to_text(v)}{suffix}{mark}" for v in row]
        results.append(",".join(items))
    return pd.DataFrame({"行号": range(1, len(results) + 1), "逐行结果": results})


# ---------------------------------------------------------------- 数据格式化

def parse_mapping_text(text):
    """解析 'k=v;k2=v2' 形式的映射文本，返回字典。"""
    mapping = {}
    for item in re.split(r"[;；\n]", text):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValueError(f"映射项格式错误（应为 原值=新值）：{item}")
        key, value = item.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"映射项的原值不能为空：{item}")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("映射内容不能为空。")
    return mapping


def replace_enum(df, column, mapping):
    """枚举值替换：按 mapping（原值字符串 -> 新值）替换字段取值。"""
    _check_columns(df, [column])
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if _is_missing(v) else mapping.get(_to_text(v), v)
    )
    return result


def format_numeric(df, columns, mode, decimals=2):
    """数值格式化：decimal（小数位）、percent（百分比）、scientific（科学计数法）。"""
    if mode not in NUMBER_MODE_LABELS:
        raise ValueError("数值格式化方式无效。")
    if not 0 <= decimals <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间。")
    _check_columns(df, columns)
    result = df.copy()
    for col in columns:
        ensure_numeric(result, col)
        series = result[col]
        if mode == "decimal":
            result[col] = series.round(decimals)
        elif mode == "percent":
            result[col] = series.map(
                lambda v: v if _is_missing(v) else f"{v * 100:.{decimals}f}%"
            )
        else:
            result[col] = series.map(
                lambda v: v if _is_missing(v) else f"{v:.{decimals}e}"
            )
    return result


def standardize_dates(df, column, precision="date"):
    """日期标准化为 ISO 8601：date -> YYYY-MM-DD；datetime -> YYYY-MM-DDTHH:MM:SS。"""
    _check_columns(df, [column])
    if precision not in DATE_PRECISION_LABELS:
        raise ValueError("日期精度必须为 date 或 datetime。")
    fmt = "%Y-%m-%d" if precision == "date" else "%Y-%m-%dT%H:%M:%S"
    result = df.copy()
    with_warnings_suppressed = pd.to_datetime(result[column], errors="coerce")
    result[column] = with_warnings_suppressed.dt.strftime(fmt)
    return result


_STRING_FUNCS = {
    "upper": str.upper,
    "lower": str.lower,
    "capitalize": str.title,
    "strip": str.strip,
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "filter_special": lambda s: re.sub(r"[^\w\s]", "", s),
}


def process_strings(df, columns, mode):
    """字符串处理：大小写转换、空格去除、特殊字符过滤。"""
    if mode not in _STRING_FUNCS:
        raise ValueError("字符串处理方式无效。")
    _check_columns(df, columns)
    func = _STRING_FUNCS[mode]
    result = df.copy()
    for col in columns:
        result[col] = result[col].map(lambda v: v if _is_missing(v) else func(str(v)))
    return result


def describe_rule(rule):
    """返回格式化规则的可读描述。"""
    kind = rule["type"]
    if kind == "enum":
        pairs = "; ".join(f"{k}={v}" for k, v in rule["mapping"].items())
        return f"枚举替换 [{rule['column']}]：{pairs}"
    if kind == "number":
        cols = ", ".join(map(str, rule["columns"]))
        return (f"数值格式化 [{cols}] 方式={NUMBER_MODE_LABELS.get(rule['mode'], rule['mode'])} "
                f"小数位={rule['decimals']}")
    if kind == "date":
        return (f"日期标准化 [{rule['column']}] "
                f"格式={DATE_PRECISION_LABELS.get(rule['precision'], rule['precision'])}")
    if kind == "string":
        cols = ", ".join(map(str, rule["columns"]))
        return f"字符串处理 [{cols}] 方式={STRING_MODE_LABELS.get(rule['mode'], rule['mode'])}"
    return f"未知规则：{kind}"


def apply_format_rule(df, rule):
    """应用单条格式化规则；规则中引用的字段不存在于 df 时跳过该规则。"""
    kind = rule["type"]
    if kind == "enum":
        if rule["column"] not in df.columns:
            return df
        return replace_enum(df, rule["column"], rule["mapping"])
    if kind == "number":
        cols = [c for c in rule["columns"] if c in df.columns]
        return format_numeric(df, cols, rule["mode"], rule["decimals"]) if cols else df
    if kind == "date":
        if rule["column"] not in df.columns:
            return df
        return standardize_dates(df, rule["column"], rule["precision"])
    if kind == "string":
        cols = [c for c in rule["columns"] if c in df.columns]
        return process_strings(df, cols, rule["mode"]) if cols else df
    raise ValueError(f"未知的格式化规则类型：{kind}")


def apply_format_rules(df, rules):
    """依次应用所有格式化规则。"""
    result = df
    for rule in rules:
        result = apply_format_rule(result, rule)
    return result


# ---------------------------------------------------------------- 数据清洗

def missing_record_stats(df):
    """缺失值统计（按记录维度）。"""
    total = int(len(df))
    per_record = df.isna().sum(axis=1)
    with_missing = int((per_record > 0).sum())
    distribution = {int(k): int(v) for k, v in per_record.value_counts().sort_index().items()}
    return {
        "总记录数": total,
        "含缺失值记录数": with_missing,
        "完整记录数": total - with_missing,
        "含缺失值记录比例": f"{(with_missing / total * 100 if total else 0):.2f}%",
        "每条记录缺失字段数分布（缺失字段数: 记录数）": distribution,
    }


def drop_missing(df, columns=None):
    """删除含缺失值的记录（可指定字段子集）。"""
    return df.dropna(subset=columns).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """
    数值字段缺失值填充。
    method: "mean"（均值）、"median"（中位数）、"mode"（众数）或任意可转为浮点数的字符串（自定义数值）。
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    if not pd.api.types.is_numeric_dtype(df[column]) or pd.api.types.is_bool_dtype(df[column]):
        raise ValueError("缺失值填充仅适用于数值型字段。")
    result = df.copy()
    series = result[column]
    method_norm = str(method).strip().lower()
    if method_norm == "mean":
        value = series.mean()
    elif method_norm == "median":
        value = series.median()
    elif method_norm == "mode":
        modes = series.mode()
        value = modes.iloc[0] if not modes.empty else np.nan
    else:
        try:
            value = float(method)
        except (TypeError, ValueError):
            raise ValueError("填充方式必须为 mean、median、mode 或具体数值。")
    if _is_missing(value):
        raise ValueError("无法计算填充值（该字段可能全部为缺失值）。")
    result[column] = series.fillna(value)
    return result


def handle_outliers(df, column, action):
    """
    异常值处理（基于 IQR 边界）。
    action: mark（新增异常标记列）、median（中位数替换）、clip（截断至边界）、missing（替换为缺失值）。
    """
    if action not in OUTLIER_ACTION_LABELS:
        raise ValueError("异常值处理方式无效。")
    ensure_numeric(df, column)
    lower, upper, _, _, _ = iqr_bounds(df[column])
    series = df[column].astype(float)
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    result = df.copy()
    if action == "mark":
        result[f"{column}_异常标记"] = mask
        return result
    result[column] = series
    if action == "clip":
        result[column] = series.clip(lower, upper)
    elif action == "missing":
        result.loc[mask, column] = np.nan
    elif action == "median":
        normal = series[~mask].dropna()
        if normal.empty:
            raise ValueError("除异常值外没有可用数据，无法计算中位数。")
        result.loc[mask, column] = float(normal.median())
    return result


def zscore_transform(df, column, threshold):
    """Z-score 标准化：新增 Z 分数列，并依据阈值标记 |Z| 超过阈值的异常记录。"""
    ensure_numeric(df, column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须为正数。")
    series = df[column].astype(float)
    mean = series.mean()
    std = series.std(ddof=0)
    if pd.isna(std) or std == 0:
        raise ValueError("该字段标准差为 0 或无有效数据，无法进行 Z-score 标准化。")
    z = (series - mean) / std
    result = df.copy()
    result[f"{column}_Z分数"] = z
    result[f"{column}_Z异常标记"] = (z.abs() > threshold).fillna(False).astype(bool)
    return result

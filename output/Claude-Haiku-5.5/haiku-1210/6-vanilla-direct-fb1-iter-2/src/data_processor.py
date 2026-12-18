"""数据格式操作与数据内容清洗模块。"""

import re
import warnings

import numpy as np
import pandas as pd

from analysis import iqr_bounds

AUTO_SPLIT_PATTERN = re.compile(r"[,;\t ]+")
DELIMITER_NAMES = {",": "逗号", ";": "分号", " ": "空格", "\t": "制表符"}
QUOTE_MARKS = {"none": "", "single": "'", "double": '"'}
AGG_FUNCS = ("first", "sum", "mean", "count", "join")
NUMERIC_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "remove_spaces", "filter_special")
MISSING_METHODS = ("drop", "mean", "median", "mode")
OUTLIER_METHODS = ("mark", "clip", "median")
ISO_FORMAT = "%Y-%m-%d"


def _require_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在。")


def _require_numeric(df, column):
    _require_column(df, column)
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def detect_delimiter(series):
    """自动识别字段中出现最多的常见分隔符（逗号/分号/空格/制表符），无则返回 None。"""
    counts = {delimiter: 0 for delimiter in DELIMITER_NAMES}
    for value in series.dropna().astype(str):
        for delimiter in counts:
            counts[delimiter] += value.count(delimiter)
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else None


def split_cell(value, delimiter="auto"):
    """按分隔符拆分单元格内容；delimiter 为 'auto' 时自动识别多种分隔符。"""
    if pd.isna(value):
        return []
    text = str(value)
    if delimiter == "auto":
        parts = AUTO_SPLIT_PATTERN.split(text)
    else:
        parts = text.split(delimiter)
    return [part.strip() for part in parts if part.strip() != ""]


def column_to_row(df, column, delimiter="auto", prefix="", suffix="",
                  quote_mode="none", mode="explode", connector=", "):
    """
    列转行（按分隔符拆分）。
    mode="explode": 每个拆分值生成一行；mode="join": 单元格内用 connector 合并。
    prefix/suffix 为前后缀文本；quote_mode 为 none/single/double 文本标记。
    """
    _require_column(df, column)
    if quote_mode not in QUOTE_MARKS:
        raise ValueError("文本标记方式只能是 none、single 或 double。")
    if mode not in ("explode", "join"):
        raise ValueError("转换模式只能是 explode 或 join。")

    mark = QUOTE_MARKS[quote_mode]

    def convert(item):
        return f"{prefix}{mark}{item}{mark}{suffix}"

    result = df.copy()
    if mode == "explode":
        result[column] = result[column].apply(
            lambda v: [convert(p) for p in split_cell(v, delimiter)]
        )
        result = result.explode(column, ignore_index=True)
    else:
        def merge(v):
            parts = split_cell(v, delimiter)
            return connector.join(convert(p) for p in parts) if parts else v

        result[column] = result[column].apply(merge)
    return result


def row_to_column(df, key_columns, pivot_column, value_column,
                  aggfunc="first", connector=", "):
    """
    行转列（长表转宽表）。
    key_columns: 聚合关键字段列表；pivot_column: 生成新列标题的字段；
    value_column: 取值字段；aggfunc: first/sum/mean/count/join。
    """
    if isinstance(key_columns, str):
        key_columns = [key_columns]
    key_columns = list(key_columns)
    if not key_columns:
        raise ValueError("请至少选择一个聚合关键字段。")
    for column in key_columns + [pivot_column, value_column]:
        _require_column(df, column)
    if len(set(key_columns + [pivot_column, value_column])) != len(key_columns) + 2:
        raise ValueError("关键字段、列字段与值字段不能重复。")
    if aggfunc not in AGG_FUNCS:
        raise ValueError("不支持的聚合方式。")

    if aggfunc == "join":
        def func(series):
            return connector.join(str(x) for x in series.dropna())
    else:
        func = aggfunc

    try:
        result = df.pivot_table(index=key_columns, columns=pivot_column,
                                values=value_column, aggfunc=func)
    except TypeError as exc:
        raise ValueError("所选聚合方式不适用于该取值字段。") from exc

    result = result.reset_index()
    result.columns = [str(column) for column in result.columns]
    return result


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def load_mapping_file(path):
    """读取枚举映射表：第一列为原值，第二列为新值。返回字典。"""
    lower = path.lower()
    if lower.endswith((".xlsx", ".xls")):
        table = pd.read_excel(path)
    elif lower.endswith(".csv"):
        table = pd.read_csv(path, encoding="utf-8-sig")
    else:
        raise ValueError("映射文件仅支持 .xlsx、.xls 或 .csv 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列：原值、新值。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[old] = new
    return mapping


def replace_enum(df, column, mapping):
    """按映射表替换枚举值（按字符串匹配原值）。"""
    _require_column(df, column)
    str_map = {str(key): value for key, value in mapping.items()}
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else str_map.get(str(v), v)
    )
    return result


def format_numeric(df, column, decimals=2, mode="decimal"):
    """数值格式化：decimal 保留小数位；percent 百分比；scientific 科学计数法。"""
    _require_column(df, column)
    if not 0 <= int(decimals) <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间。")
    decimals = int(decimals)
    if mode not in NUMERIC_MODES:
        raise ValueError("不支持的数值格式类型。")
    result = df.copy()
    numeric = pd.to_numeric(result[column], errors="coerce")
    if mode == "decimal":
        result[column] = numeric.round(decimals)
    elif mode == "percent":
        result[column] = numeric.map(
            lambda x: f"{x * 100:.{decimals}f}%" if pd.notna(x) else np.nan
        )
    else:
        result[column] = numeric.map(
            lambda x: f"{x:.{decimals}e}" if pd.notna(x) else np.nan
        )
    return result


def standardize_dates(df, column, date_format="ISO"):
    """日期标准化：ISO 表示 YYYY-MM-DD，否则使用自定义 strftime 格式。无法解析的值保持原样。"""
    _require_column(df, column)
    fmt = ISO_FORMAT if str(date_format).upper() == "ISO" else date_format
    result = df.copy()
    original = result[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result[column] = formatted.where(parsed.notna(), original)
    return result


def process_strings(df, column, mode="upper"):
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    _require_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("不支持的字符串处理方式。")
    result = df.copy()
    series = result[column]
    mask = series.notna()
    text = series[mask].astype(str)

    if mode == "upper":
        new_values = text.str.upper()
    elif mode == "lower":
        new_values = text.str.lower()
    elif mode == "title":
        new_values = text.str.title()
    elif mode == "remove_spaces":
        new_values = text.str.replace(r"\s+", "", regex=True)
    else:
        new_values = text.str.replace(r"[^\w\s]", "", regex=True)

    result[column] = series.astype(object)
    result.loc[mask, column] = new_values
    return result


def apply_format_rules(df, rules):
    """依次应用导出格式规则列表。规则为字典：type / column 及对应参数。"""
    result = df
    for rule in rules:
        kind = rule["type"]
        column = rule["column"]
        if column not in result.columns:
            continue
        if kind == "numeric":
            result = format_numeric(result, column, rule.get("decimals", 2),
                                    rule.get("mode", "decimal"))
        elif kind == "date":
            result = standardize_dates(result, column, rule.get("format", "ISO"))
        elif kind == "string":
            result = process_strings(result, column, rule.get("mode", "upper"))
        elif kind == "mapping":
            result = replace_enum(result, column, rule["mapping"])
        else:
            raise ValueError(f"未知的格式规则类型：{kind}")
    return result


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def missing_by_field(df):
    """按字段统计缺失数量与缺失比例。"""
    total = len(df)
    rows = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        rows.append({
            "字段名": str(column),
            "缺失数量": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "缺失数量", "缺失比例"])


def missing_by_record(df):
    """按记录统计存在缺失值的行（行号从 1 开始）。"""
    counts = df.isna().sum(axis=1).to_numpy()
    total_columns = max(df.shape[1], 1)
    positions = np.flatnonzero(counts > 0)
    return pd.DataFrame({
        "行号": positions + 1,
        "缺失字段数": counts[positions].astype(int),
        "缺失比例": np.round(counts[positions] / total_columns, 4),
    }, columns=["行号", "缺失字段数", "缺失比例"])


def _parse_custom_value(raw, series):
    if raw == "":
        raise ValueError("自定义填充值不能为空。")
    if pd.api.types.is_numeric_dtype(series):
        try:
            return float(raw)
        except ValueError:
            raise ValueError("数值型字段的自定义填充值必须为数字。") from None
    return raw


def handle_missing_values_fill(df, column, method):
    """
    处理缺失值并返回新的 DataFrame。
    method: "drop" 删除缺失记录；"mean" 均值；"median" 中位数；
            "mode" 众数；"custom:<值>" 自定义值填充。
    """
    _require_column(df, column)
    result = df.copy()
    series = result[column]

    if method.startswith("custom:"):
        value = _parse_custom_value(method[len("custom:"):], series)
        result[column] = series.fillna(value)
        return result

    method = method.lower()
    if method == "drop":
        return result.dropna(subset=[column]).reset_index(drop=True)

    if method in ("mean", "median"):
        if not pd.api.types.is_numeric_dtype(series):
            raise ValueError("均值/中位数填充仅适用于数值型字段。")
        value = series.mean() if method == "mean" else series.median()
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数。")
        value = modes.iloc[0]
    else:
        raise ValueError("不支持的缺失值处理方法。")

    result[column] = series.fillna(value)
    return result


# ---------------------------------------------------------------------------
# 异常值处理
# ---------------------------------------------------------------------------

def zscore_normalize(df, column, threshold=3.0):
    """
    Z-score 标准化：新增 {column}_zscore 列与 {column}_zscore_outlier 异常标记列
    （|z| > threshold 视为异常）。
    """
    _require_numeric(df, column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    result = df.copy()
    series = result[column].astype(float)
    mean = series.mean()
    std = series.std()
    if pd.isna(std) or std == 0:
        z_scores = series * 0.0
    else:
        z_scores = (series - mean) / std
    result[f"{column}_zscore"] = z_scores
    result[f"{column}_zscore_outlier"] = z_scores.abs() > threshold
    return result


def handle_outliers(df, column, method="mark"):
    """
    基于 IQR 的异常值处理。
    method: "mark" 新增标记列；"clip" 替换为 IQR 边界；"median" 替换为中位数。
    """
    _require_numeric(df, column)
    if method not in OUTLIER_METHODS:
        raise ValueError("不支持的异常值处理方式。")
    result = df.copy()
    series = result[column]
    lower, upper = iqr_bounds(series)
    mask = (series < lower) | (series > upper)
    if method == "mark":
        result[f"{column}_outlier"] = mask
    elif method == "clip":
        result[column] = series.clip(lower, upper)
    else:
        result.loc[mask, column] = series.median()
    return result

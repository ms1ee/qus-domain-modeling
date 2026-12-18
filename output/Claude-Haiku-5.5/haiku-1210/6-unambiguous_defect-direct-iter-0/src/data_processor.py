"""数据格式操作、数据格式化、缺失值与异常值处理模块。"""

import os
import re
import warnings

import numpy as np
import pandas as pd

from src import analysis

DELIMITER_CANDIDATES = (",", ";", " ", "\t")
QUOTE_MODES = ("none", "double", "single", "minimal")
NUMERIC_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill", "unknown")
OUTLIER_METHODS = ("mark", "remove", "replace_median", "clip")
OUTLIER_DETECTORS = ("iqr", "zscore")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")


def _check_columns(df, columns):
    for col in columns:
        _check_column(df, col)


# ---------------------------------------------------------------------------
# 行列转换模块
# ---------------------------------------------------------------------------

def detect_delimiter(series):
    """自动识别常见分隔符（逗号/分号/空格/Tab），返回出现最多的分隔符。"""
    texts = series.dropna().astype(str)
    best, best_count = ",", 0
    for delim in DELIMITER_CANDIDATES:
        count = int(texts.str.contains(re.escape(delim), regex=True).sum())
        if count > best_count:
            best, best_count = delim, count
    return best


def rows_to_columns(df, key_columns, value_column, prefix="", suffix="", connector="_"):
    """行转列：按聚合关键字段分组，将值字段的多行展开为多列。"""
    key_columns = list(key_columns)
    if not key_columns:
        raise ValueError("请至少选择一个聚合关键字段")
    _check_columns(df, key_columns + [value_column])
    if value_column in key_columns:
        raise ValueError("值字段不能同时作为聚合关键字段")
    work = df[key_columns + [value_column]].copy()
    work["__seq__"] = work.groupby(key_columns).cumcount() + 1
    wide = work.pivot(index=key_columns, columns="__seq__", values=value_column)
    wide.columns = [
        f"{prefix}{value_column}{connector}{int(seq)}{suffix}" for seq in wide.columns
    ]
    return wide.reset_index()


def _split_text(value, delimiter):
    if pd.isna(value):
        return [np.nan]
    parts = [p.strip() for p in str(value).split(delimiter)]
    parts = [p for p in parts if p != ""]
    return parts if parts else [np.nan]


def columns_to_rows_explode(df, column, delimiter=None, prefix="", suffix=""):
    """列转行：按分隔符拆分字段内容并展开为多行。delimiter 为 None 时自动识别。"""
    _check_column(df, column)
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
    result = df.copy()
    result[column] = result[column].map(lambda v: _split_text(v, delimiter))
    result = result.explode(column, ignore_index=True)
    if prefix or suffix:
        result[column] = result[column].map(
            lambda v: v if pd.isna(v) else f"{prefix}{v}{suffix}"
        )
    return result


def _quote(text, mode, connector):
    if mode == "none":
        return text
    if mode == "double":
        return '"' + text.replace('"', '""') + '"'
    if mode == "single":
        return "'" + text.replace("'", "''") + "'"
    # minimal: 仅在文本包含连接符、引号或换行时加双引号
    special = [connector, '"', "'", "\n", "\t"]
    if any(s and s in text for s in special):
        return '"' + text.replace('"', '""') + '"'
    return text


def rows_join_text(df, columns, output_column="合并文本", connector=",",
                   prefix="", suffix="", quote_mode="none"):
    """逐行模式：将每行所选字段合并为一段文本，支持连接符、前后缀与文本标记。"""
    columns = list(columns)
    if not columns:
        raise ValueError("请至少选择一个需要合并的字段")
    _check_columns(df, columns)
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记方式：{quote_mode}")
    if not output_column:
        raise ValueError("结果字段名不能为空")

    def build(values):
        parts = []
        for v in values:
            text = "" if pd.isna(v) else f"{prefix}{v}{suffix}"
            parts.append(_quote(text, quote_mode, connector))
        return connector.join(parts)

    result = df.copy()
    result[output_column] = [build(r) for r in df[columns].itertuples(index=False, name=None)]
    return result


# ---------------------------------------------------------------------------
# 数据格式化模块
# ---------------------------------------------------------------------------

def load_mapping_table(path):
    """读取枚举映射表（第一列原值，第二列新值），返回字典。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        try:
            table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        except UnicodeDecodeError:
            table = pd.read_csv(path, dtype=str, encoding="gbk")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 .csv / .xlsx / .xls 格式")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）")
    table = table.iloc[:, :2].dropna(subset=[table.columns[0]])
    return {str(k).strip(): v for k, v in zip(table.iloc[:, 0], table.iloc[:, 1])}


def replace_enum_values(df, column, mapping):
    """根据映射表替换枚举值，未匹配的值保持不变。"""
    _check_column(df, column)
    str_map = {str(k).strip(): v for k, v in mapping.items()}
    result = df.copy()
    result[column] = result[column].map(
        lambda v: str_map.get(str(v).strip(), v) if pd.notna(v) else v
    )
    return result


def format_numeric(df, columns, decimals=2, mode="decimal"):
    """数值格式化：decimal 保留小数；percent 转百分比字符串；scientific 科学计数法字符串。"""
    if mode not in NUMERIC_MODES:
        raise ValueError(f"不支持的数值格式：{mode}")
    if not isinstance(decimals, int) or isinstance(decimals, bool) or not 0 <= decimals <= 10:
        raise ValueError("小数位数必须为 0-10 之间的整数")
    result = df.copy()
    for col in columns:
        _check_column(result, col)
        values = analysis.to_numeric_series(result[col])
        if mode == "decimal":
            result[col] = values.round(decimals)
        elif mode == "percent":
            result[col] = values.map(
                lambda x: np.nan if pd.isna(x) else f"{x * 100:.{decimals}f}%"
            )
        else:
            result[col] = values.map(
                lambda x: np.nan if pd.isna(x) else f"{x:.{decimals}e}"
            )
    return result


def _parse_dates(series):
    if pd.api.types.is_datetime64_any_dtype(series):
        return series
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.to_datetime(series, errors="coerce")


def standardize_dates(df, columns, date_format="%Y-%m-%d"):
    """日期标准化：按指定格式输出（默认 ISO 8601）；无法解析的值保持原样。"""
    result = df.copy()
    for col in columns:
        _check_column(result, col)
        parsed = _parse_dates(result[col])
        formatted = parsed.dt.strftime(date_format)
        result[col] = formatted.where(parsed.notna(), result[col])
    return result


def process_strings(df, columns, mode):
    """字符串处理：大小写转换、去空格、特殊字符过滤。"""
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    _check_columns(df, columns)

    def transform(value):
        if pd.isna(value):
            return value
        text = str(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "strip":
            return text.strip()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^\w\s]", "", text)

    result = df.copy()
    for col in columns:
        result[col] = result[col].map(transform)
    return result


def apply_format_config(df, config):
    """按已配置的格式化规则处理数据副本，用于导出时应用格式化。

    config 结构（均可选，键为字段名）：
      enum_mappings: {字段: {原值: 新值}}
      numeric: {字段: {"decimals": int, "mode": str}}
      date: {字段: 日期格式字符串}
      string: {字段: 处理模式}
    """
    result = df.copy()
    if not config:
        return result
    for col, mapping in (config.get("enum_mappings") or {}).items():
        if col in result.columns:
            result = replace_enum_values(result, col, mapping)
    for col, rule in (config.get("numeric") or {}).items():
        if col in result.columns and analysis.is_numeric_column(result[col]):
            result = format_numeric(result, [col], rule.get("decimals", 2), rule.get("mode", "decimal"))
    for col, fmt in (config.get("date") or {}).items():
        if col in result.columns:
            result = standardize_dates(result, [col], fmt)
    for col, mode in (config.get("string") or {}).items():
        if col in result.columns:
            result = process_strings(result, [col], mode)
    return result


# ---------------------------------------------------------------------------
# 数据内容清洗模块
# ---------------------------------------------------------------------------

def missing_statistics(df):
    """缺失值统计：返回 (字段级统计表, 记录级统计字典)。"""
    total_rows = len(df)
    field_rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        field_rows.append({
            "字段名": str(col),
            "缺失数量": missing,
            "缺失比例": missing / total_rows if total_rows else 0.0,
        })
    field_df = pd.DataFrame(field_rows, columns=["字段名", "缺失数量", "缺失比例"])
    missing_records = int(df.isna().any(axis=1).sum())
    summary = {
        "总记录数": total_rows,
        "含缺失值记录数": missing_records,
        "完整记录数": total_rows - missing_records,
        "含缺失值记录比例": missing_records / total_rows if total_rows else 0.0,
    }
    return field_df, summary


def drop_missing(df, columns=None, how="any"):
    """删除缺失值记录。how='any' 任一指定字段缺失即删除；'all' 全部缺失才删除。"""
    if how not in ("any", "all"):
        raise ValueError("删除规则必须为 any 或 all")
    if columns:
        _check_columns(df, columns)
    return df.dropna(subset=list(columns) if columns else None, how=how).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """缺失值填充。

    method 可选：
      mean / median / zero：仅数值型字段
      mode：众数；unknown：填充 "未知"
      ffill：前向填充；bfill：后向填充
    返回填充后的 DataFrame（原 df 不被修改）。
    """
    _check_column(df, column)
    method = str(method).strip().lower()
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}")

    result = df.copy()
    series = result[column]

    if method == "ffill":
        result[column] = series.ffill()
        return result
    if method == "bfill":
        result[column] = series.bfill()
        return result
    if method == "unknown":
        result[column] = series.fillna("未知")
        return result
    if method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有可用的众数（全部为缺失值）")
        result[column] = series.fillna(modes.iloc[0])
        return result

    # mean / median / zero 仅适用于数值型字段
    if not analysis.is_numeric_column(series):
        raise ValueError(f"字段 '{column}' 不是数值型字段，无法使用 {method} 填充")
    values = analysis.to_numeric_series(series)
    if method == "zero":
        fill_value = 0.0
    elif method == "mean":
        fill_value = values.mean()
    else:
        fill_value = values.median()
    if pd.isna(fill_value):
        raise ValueError("该字段没有有效数值，无法计算填充值")
    result[column] = values.fillna(fill_value)
    return result


def zscore_normalize(df, column):
    """Z-score 标准化：新增 '<字段>_zscore' 列。"""
    _check_column(df, column)
    z = analysis.zscore_series(df[column])
    result = df.copy()
    result[f"{column}_zscore"] = z
    return result


def handle_outliers(df, column, method="mark", detector="iqr", threshold=3.0):
    """异常值处理。

    detector: iqr（四分位距）或 zscore（阈值）
    method: mark（新增标记列）、remove（删除）、replace_median（中位数替换）、clip（截断到边界）
    """
    _check_column(df, column)
    if method not in OUTLIER_METHODS:
        raise ValueError(f"不支持的异常值处理方式：{method}")
    if detector not in OUTLIER_DETECTORS:
        raise ValueError(f"不支持的异常值检测方法：{detector}")

    series = analysis.to_numeric_series(df[column])
    if detector == "iqr":
        mask = analysis.iqr_outlier_mask(series)
        low, high = analysis.iqr_bounds(series)
    else:
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0")
        mask = analysis.zscore_outlier_mask(series, threshold)
        mean = series.mean()
        std = series.std(ddof=1)
        low, high = mean - threshold * std, mean + threshold * std

    result = df.copy()
    if method == "mark":
        result[f"{column}_是否异常"] = mask.values
        return result
    if method == "remove":
        return result[~mask.values].reset_index(drop=True)
    if method == "replace_median":
        normal_values = series[~mask]
        if normal_values.empty:
            raise ValueError("所有记录均被识别为异常值，无法计算替换值")
        median = float(normal_values.median())
        converted = series.copy()
        converted[mask] = median
        result[column] = converted
        return result
    # clip
    result[column] = series.clip(lower=low, upper=high)
    return result

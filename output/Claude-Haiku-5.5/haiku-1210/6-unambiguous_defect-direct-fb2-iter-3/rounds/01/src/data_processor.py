"""数据格式操作（行列转换、枚举替换、数值/日期/字符串格式化）与缺失值处理模块。"""
import os
import re
import warnings

import pandas as pd

FILL_METHOD_LABELS = {
    "mean": "均值（仅数值型）",
    "median": "中位数（仅数值型）",
    "mode": "众数（出现频率最高的值）",
    "zero": "0（仅数值型）",
    "ffill": "前向填充（沿用上一个有效值）",
    "bfill": "后向填充（沿用下一个有效值）",
}
FILL_METHODS = tuple(FILL_METHOD_LABELS)

AGGREGATION_LABELS = {
    "first": "取首个值",
    "sum": "求和",
    "mean": "平均值",
    "count": "计数",
    "max": "最大值",
    "min": "最小值",
    "join": "文本连接（使用连接符）",
}
AGGREGATIONS = tuple(AGGREGATION_LABELS)

QUOTE_PAIRS = {
    "none": ("", ""),
    "double": ('"', '"'),
    "single": ("'", "'"),
    "backtick": ("`", "`"),
    "bracket": ("[", "]"),
}
QUOTE_MODE_LABELS = {
    "none": "不加标记",
    "double": '双引号 "..."',
    "single": "单引号 '...'",
    "backtick": "反引号 `...`",
    "bracket": "方括号 [...]",
    "csv": "CSV 规则（仅当内容含分隔符或引号时加双引号）",
}

NUMBER_FORMAT_LABELS = {
    "fixed": "固定小数位数",
    "percent": "百分比",
    "scientific": "科学计数法",
}
NUMBER_FORMAT_MODES = tuple(NUMBER_FORMAT_LABELS)

DATE_FORMAT_PRESETS = {
    "ISO 8601 日期 (YYYY-MM-DD)": "%Y-%m-%d",
    "ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)": "%Y-%m-%dT%H:%M:%S",
    "斜杠日期 (YYYY/MM/DD)": "%Y/%m/%d",
    "中文日期 (YYYY年MM月DD日)": "%Y年%m月%d日",
}

STRING_MODE_LABELS = {
    "upper": "转换为大写",
    "lower": "转换为小写",
    "title": "首字母大写",
    "strip": "去除首尾空格",
    "remove_spaces": "去除所有空格",
    "filter_special": "过滤特殊字符（保留字母、数字、下划线、汉字）",
}
STRING_MODES = tuple(STRING_MODE_LABELS)


# ---------------------------------------------------------------------------
# 基础辅助函数
# ---------------------------------------------------------------------------
def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在。")


def _is_numeric(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    _check_column(df, column)
    series = df[column]
    if _is_numeric(series):
        return series
    converted = pd.to_numeric(series, errors="coerce")
    if converted.notna().sum() < series.notna().sum():
        raise ValueError(f"字段 '{column}' 包含非数值内容，无法按数值处理。")
    return converted


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------
def missing_statistics(df: pd.DataFrame):
    """返回 (按字段统计表, 按记录统计表, 存在缺失值的记录数)。"""
    total = max(len(df), 1)
    missing_per_field = df.isna().sum()
    field_stats = pd.DataFrame({
        "field": [str(c) for c in df.columns],
        "missing_count": missing_per_field.values.astype(int),
        "missing_ratio": (missing_per_field.values / total * 100).round(2),
    })
    per_record = df.isna().sum(axis=1)
    record_stats = (per_record.value_counts().sort_index()
                    .rename_axis("missing_fields").reset_index(name="record_count"))
    record_stats["ratio"] = (record_stats["record_count"] / total * 100).round(2)
    rows_with_missing = int((per_record > 0).sum())
    return field_stats, record_stats, rows_with_missing


def delete_missing_values(df: pd.DataFrame, columns=None, how: str = "any") -> pd.DataFrame:
    if how not in ("any", "all"):
        raise ValueError("删除方式必须为 'any' 或 'all'。")
    if columns is not None:
        for column in columns:
            _check_column(df, column)
    return df.dropna(subset=columns, how=how).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """使用指定方法填充字段缺失值，返回填充后的新 DataFrame。"""
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方式：{method}。可选：{', '.join(FILL_METHODS)}")
    result = df.copy()
    series = df[column]

    if method == "ffill":
        result[column] = series.ffill()
        return result
    if method == "bfill":
        result[column] = series.bfill()
        return result
    if method == "zero":
        if not _is_numeric(series):
            raise ValueError("0 填充仅适用于数值型字段。")
        result[column] = series.fillna(0)
        return result
    if method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数。")
        result[column] = series.fillna(modes.iloc[0])
        return result

    values = _numeric_series(df, column)
    clean = values.dropna()
    if clean.empty:
        raise ValueError("该字段没有有效数值，无法计算填充值。")
    fill_value = clean.mean() if method == "mean" else clean.median()
    result[column] = values.fillna(float(fill_value))
    return result


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------
def row_to_column(df, key_columns, pivot_column, value_column, aggfunc="first",
                  connector="", prefix="", suffix=""):
    """行转列（透视）。

    key_columns: 聚合关键字段列表；pivot_column: 生成新列标题的字段；
    value_column: 取值字段；aggfunc: 聚合方式；
    connector: 仅 join 模式下，值之间的连接符；
    prefix/suffix: 新列标题的前缀/后缀；join 模式下同时应用于每个值。
    """
    keys = list(key_columns)
    if not keys:
        raise ValueError("请至少指定一个聚合关键字段。")
    for column in keys + [pivot_column, value_column]:
        _check_column(df, column)
    if aggfunc not in AGGREGATIONS:
        raise ValueError(f"不支持的聚合方式：{aggfunc}。")

    if aggfunc == "join":
        data = df[keys + [pivot_column, value_column]].copy()
        data[value_column] = data[value_column].map(
            lambda v: "" if pd.isna(v) else f"{prefix}{v}{suffix}")
        wide = (data.groupby(keys + [pivot_column], sort=False)[value_column]
                .agg(lambda items: connector.join(x for x in items if x != ""))
                .unstack(pivot_column))
    else:
        wide = df.pivot_table(index=keys, columns=pivot_column,
                              values=value_column, aggfunc=aggfunc)

    wide.columns = [f"{prefix}{col}{suffix}" for col in wide.columns]
    wide = wide.reset_index()
    wide.columns.name = None
    return wide


def detect_delimiter(series: pd.Series):
    """自动识别字段中最常见的分隔符（逗号/分号/空格/制表符），无法识别时返回 None。"""
    values = series.dropna().astype(str)
    if values.empty:
        return None
    best, best_count = None, 0
    for candidate in (",", ";", " ", "\t"):
        count = int(values.str.count(re.escape(candidate)).sum())
        if count > best_count:
            best, best_count = candidate, count
    return best


def _apply_quote(value, quote_mode: str, delimiter: str, prefix: str, suffix: str) -> str:
    text = str(value)
    if quote_mode == "csv":
        if delimiter in text or '"' in text or "\n" in text:
            text = '"' + text.replace('"', '""') + '"'
    else:
        left, right = QUOTE_PAIRS[quote_mode]
        text = f"{left}{text}{right}"
    return f"{prefix}{text}{suffix}"


def column_to_row(df, column, delimiter=None, prefix="", suffix="", quote_mode="none"):
    """列转行：按分隔符拆分字段内容并逐行展开，可添加前缀/后缀及文本标记。"""
    _check_column(df, column)
    if quote_mode not in QUOTE_MODE_LABELS:
        raise ValueError(f"不支持的文本标记方式：{quote_mode}。")
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
        if delimiter is None:
            raise ValueError("未能自动识别分隔符，请手动指定分隔符。")
    if delimiter == "":
        raise ValueError("分隔符不能为空。")

    result = df.copy()
    result[column] = result[column].apply(
        lambda v: [] if pd.isna(v) else
        [part.strip() for part in str(v).split(delimiter) if part.strip() != ""])
    result = result.explode(column, ignore_index=True)
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else _apply_quote(v, quote_mode, delimiter, prefix, suffix))
    return result


# ---------------------------------------------------------------------------
# 枚举值替换
# ---------------------------------------------------------------------------
def _read_table_csv(path: str) -> pd.DataFrame:
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, dtype=str, keep_default_na=False, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("无法识别映射文件编码，请使用 UTF-8 或 GBK 编码。")


def load_mapping_file(path: str) -> dict:
    """读取映射文件（csv/xlsx）：第一列为原值，第二列为新值。"""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = _read_table_csv(path)
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 csv、xlsx 或 xls 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列：第一列为原值，第二列为新值。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old) or str(old).strip() == "":
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new)
    if not mapping:
        raise ValueError("映射文件中没有有效的映射关系。")
    return mapping


def _normalize_key(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def replace_enum_values(df, column, mapping: dict):
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射关系为空，无法执行替换。")
    normalized = {str(k).strip(): v for k, v in mapping.items()}
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else normalized.get(_normalize_key(v), v))
    return result


# ---------------------------------------------------------------------------
# 数值、日期、字符串格式化
# ---------------------------------------------------------------------------
def format_numeric(df, column, decimals=2, mode="fixed"):
    """数值格式化：固定小数位 / 百分比 / 科学计数法。"""
    values = _numeric_series(df, column)
    if mode not in NUMBER_FORMAT_MODES:
        raise ValueError(f"不支持的数值格式：{mode}。")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 10:
        raise ValueError("小数位数必须为 0-10 之间的整数。")
    result = df.copy()
    if mode == "fixed":
        result[column] = values.round(decimals)
    elif mode == "percent":
        result[column] = (values * 100).map(
            lambda v: v if pd.isna(v) else f"{v:.{decimals}f}%")
    else:
        result[column] = values.map(
            lambda v: v if pd.isna(v) else f"{v:.{decimals}e}")
    return result


def standardize_dates(df, column, date_format="%Y-%m-%d"):
    """日期标准化，返回 (结果 DataFrame, 无法识别的日期数量)。"""
    _check_column(df, column)
    result = df.copy()
    original = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    invalid = int((original.notna() & parsed.isna()).sum())
    result[column] = parsed.dt.strftime(date_format)
    return result, invalid


def _filter_special(text: str) -> str:
    return re.sub(r"[^0-9A-Za-z_\u4e00-\u9fff]", "", text)


_STRING_FUNCS = {
    "upper": str.upper,
    "lower": str.lower,
    "title": str.title,
    "strip": str.strip,
    "remove_spaces": lambda text: re.sub(r"\s+", "", text),
    "filter_special": _filter_special,
}


def process_strings(df, column, mode):
    _check_column(df, column)
    if mode not in _STRING_FUNCS:
        raise ValueError(f"不支持的字符串处理方式：{mode}。")
    func = _STRING_FUNCS[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


def apply_format_rules(df, rules: dict):
    """按已配置的格式规则依次处理数据。

    rules 结构：
      {"enum": {字段: {原值: 新值}},
       "numeric": {字段: (小数位数, 模式)},
       "date": {字段: 日期格式},
       "string": {字段: 处理模式}}
    """
    result = df.copy()
    for column, mapping in rules.get("enum", {}).items():
        if column in result.columns:
            result = replace_enum_values(result, column, mapping)
    for column, (decimals, mode) in rules.get("numeric", {}).items():
        if column in result.columns:
            result = format_numeric(result, column, decimals, mode)
    for column, date_format in rules.get("date", {}).items():
        if column in result.columns:
            result, _ = standardize_dates(result, column, date_format)
    for column, mode in rules.get("string", {}).items():
        if column in result.columns:
            result = process_strings(result, column, mode)
    return result

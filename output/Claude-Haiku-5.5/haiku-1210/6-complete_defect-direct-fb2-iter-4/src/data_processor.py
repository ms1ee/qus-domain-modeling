"""数据格式操作：缺失值处理、行列转换、枚举替换、数值/日期/字符串格式化及格式化规则。"""
import os
import re
import warnings

import numpy as np
import pandas as pd

VALID_FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero", "drop")
FILL_METHOD_LABELS = {
    "mean": "均值填充",
    "median": "中位数填充",
    "mode": "众数填充",
    "ffill": "前值填充",
    "bfill": "后值填充",
    "zero": "填充为0",
    "drop": "删除缺失记录",
}
NUMERIC_FILL_METHODS = ("mean", "median", "zero")

QUOTE_MODES = {"none": "无标记", "single": "单引号", "double": "双引号"}
NUMERIC_FORMAT_MODES = {"decimal": "小数位数", "percent": "百分比", "scientific": "科学计数法"}
DATE_FORMATS = {
    "%Y-%m-%d": "YYYY-MM-DD",
    "%Y/%m/%d": "YYYY/MM/DD",
    "%Y年%m月%d日": "YYYY年MM月DD日",
    "%Y%m%d": "YYYYMMDD",
}
STRING_MODES = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "remove_spaces": "去除所有空格",
    "remove_special": "过滤特殊字符（保留中英文和数字）",
}


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段“{column}”不存在。")


# ---------------- 缺失值 ----------------

def handle_missing_values_fill(df, column, method):
    """对指定字段的缺失值进行处理，返回处理后的 DataFrame。

    method: mean / median / mode / ffill / bfill / zero / drop（drop 表示删除该字段缺失的记录）。
    """
    _check_column(df, column)
    if method not in VALID_FILL_METHODS:
        raise ValueError(f"不支持的处理方式：{method}")
    result = df.copy()
    series = result[column]

    if method == "drop":
        return result.dropna(subset=[column]).reset_index(drop=True)

    if method in NUMERIC_FILL_METHODS:
        numeric = pd.to_numeric(series, errors="coerce")
        if numeric.notna().sum() == 0:
            raise ValueError(f"字段“{column}”没有可用于计算的数值。")
        if method == "mean":
            fill = numeric.mean()
        elif method == "median":
            fill = numeric.median()
        else:
            fill = 0
        if pd.api.types.is_numeric_dtype(series):
            result[column] = series.fillna(fill)
        else:
            result[column] = numeric.fillna(fill)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError(f"字段“{column}”没有可用的众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    return result


def missing_statistics(df):
    """返回 (字段维度缺失统计, 记录维度缺失统计) 两个 DataFrame。"""
    total = len(df)
    field_rows = []
    for col in df.columns:
        miss = int(df[col].isna().sum())
        field_rows.append({
            "字段名": col,
            "缺失数": miss,
            "缺失比例(%)": round(miss / total * 100, 2) if total else 0.0,
        })
    field_df = pd.DataFrame(field_rows, columns=["字段名", "缺失数", "缺失比例(%)"])

    per_row = df.isna().sum(axis=1)
    dist = per_row.value_counts().sort_index()
    record_df = pd.DataFrame({
        "缺失字段数": [int(i) for i in dist.index],
        "记录数": [int(v) for v in dist.values],
    })
    record_df["记录占比(%)"] = (record_df["记录数"] / total * 100).round(2) if total else 0.0
    return field_df, record_df


def delete_missing_rows(df, columns=None):
    """删除指定字段（默认全部字段）中含缺失值的记录。"""
    if columns:
        for col in columns:
            _check_column(df, col)
    return df.dropna(subset=columns if columns else None).reset_index(drop=True)


# ---------------- 行列转换 ----------------

def row_to_column(df, key_column, value_column, delimiter=",", connector="", prefix="", suffix=""):
    """行转列：按聚合键分组，将值字段合并为一个单元格。

    每个值的拼接形式为：prefix + connector + value + suffix，各值之间以 delimiter 分隔。
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键与值字段不能相同。")
    subset = df[[key_column, value_column]].dropna(subset=[value_column])

    def _join(values):
        return delimiter.join(f"{prefix}{connector}{v}{suffix}" for v in values)

    grouped = subset.groupby(key_column, sort=False)[value_column].apply(_join)
    result = grouped.reset_index()
    result.columns = [key_column, f"{value_column}_合并"]
    return result


def _quote(value, quote):
    text = str(value)
    if quote == "single":
        return f"'{text}'"
    if quote == "double":
        return f'"{text}"'
    return text


def column_to_row(df, columns, mode="melt", id_columns=None, delimiter=",",
                  connector="=", prefix="", suffix="", quote="none"):
    """列转行。

    mode = "melt": 宽表转长表，所选字段名与值转换为“字段名”“值”两列，保留标识字段。
    mode = "row" : 逐行模式，每行将所选字段拼接为一个文本，格式为
                   prefix + 字段名 + connector + 带标记的值 + suffix，以 delimiter 分隔。
    """
    for col in columns:
        _check_column(df, col)
    ids = list(id_columns or [])
    for col in ids:
        _check_column(df, col)

    if mode == "melt":
        melted = df.melt(id_vars=ids, value_vars=columns, var_name="字段名", value_name="值")
        return melted.reset_index(drop=True)

    if mode == "row":
        if quote not in QUOTE_MODES:
            raise ValueError("文本标记模式无效。")
        records = []
        for _, row in df.iterrows():
            items = []
            for col in columns:
                val = row[col]
                if pd.isna(val):
                    continue
                items.append(f"{prefix}{col}{connector}{_quote(val, quote)}{suffix}")
            rec = {c: row[c] for c in ids}
            rec["合并结果"] = delimiter.join(items)
            records.append(rec)
        return pd.DataFrame(records, columns=ids + ["合并结果"])

    raise ValueError("列转行模式无效。")


# ---------------- 枚举替换 ----------------

def replace_enum_values(df, column, mapping):
    """按映射表替换枚举值，未在映射表中的值保持不变。"""
    _check_column(df, column)
    normalized = {str(k).strip(): v for k, v in mapping.items()}
    result = df.copy()

    def _replace(value):
        if pd.isna(value):
            return value
        return normalized.get(str(value).strip(), value)

    result[column] = result[column].map(_replace)
    return result


def load_mapping_file(path):
    """读取映射表（.xlsx/.xls/.csv），第一行为表头，第一列为原值，第二列为新值。"""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        frame = pd.read_excel(path, header=0)
    elif ext == ".csv":
        frame = pd.read_csv(path, encoding="utf-8-sig")
    else:
        raise ValueError("映射文件仅支持 .xlsx/.xls/.csv 格式。")
    if frame.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、新值。")
    frame = frame.dropna(subset=[frame.columns[0]])
    mapping = {}
    for _, row in frame.iloc[:, :2].iterrows():
        key = str(row.iloc[0]).strip()
        new_value = row.iloc[1]
        mapping[key] = "" if pd.isna(new_value) else new_value
    if not mapping:
        raise ValueError("映射表中没有有效的映射记录。")
    return mapping


# ---------------- 格式化 ----------------

def format_numeric(df, columns, decimals=2, mode="decimal"):
    """数值格式化：小数位数（数值）、百分比（字符串）、科学计数法（字符串）。"""
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError("数值格式化模式无效。")
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为非负整数。")
    result = df.copy()
    for col in columns:
        _check_column(result, col)
        numeric = pd.to_numeric(result[col], errors="coerce")
        if mode == "decimal":
            result[col] = numeric.round(decimals)
        elif mode == "percent":
            result[col] = numeric.map(
                lambda x: np.nan if pd.isna(x) else f"{x * 100:.{decimals}f}%")
        else:
            result[col] = numeric.map(
                lambda x: np.nan if pd.isna(x) else f"{x:.{decimals}e}")
    return result


def standardize_dates(df, column, fmt="%Y-%m-%d"):
    """日期标准化：统一输出为指定格式；无法解析的值保持原样。"""
    _check_column(df, column)
    if fmt not in DATE_FORMATS:
        raise ValueError("日期格式无效。")
    result = df.copy()
    original = result[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result[column] = formatted.where(parsed.notna(), original)
    return result


def process_strings(df, column, mode):
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效。")

    def _process(value):
        if pd.isna(value):
            return value
        text = value if isinstance(value, str) else str(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", text)

    result = df.copy()
    result[column] = result[column].map(_process)
    return result


# ---------------- 格式化规则 ----------------

def new_format_config():
    """创建空的格式化规则集合。"""
    return {"enum": [], "numeric": [], "date": [], "string": []}


def describe_format_config(config):
    """将格式化规则转换为可读文本列表。"""
    lines = []
    for rule in config.get("enum", []):
        lines.append(f"[枚举替换] 字段“{rule['column']}”，映射 {len(rule['mapping'])} 条")
    for rule in config.get("numeric", []):
        lines.append(f"[数值格式化] 字段 {rule['columns']}，"
                     f"{NUMERIC_FORMAT_MODES[rule['mode']]}，小数位 {rule['decimals']}")
    for rule in config.get("date", []):
        lines.append(f"[日期标准化] 字段“{rule['column']}”，格式 {DATE_FORMATS[rule['fmt']]}")
    for rule in config.get("string", []):
        lines.append(f"[字符串处理] 字段“{rule['column']}”，{STRING_MODES[rule['mode']]}")
    return lines


def apply_format_config(df, config):
    """按规则集合依次应用格式化，返回新 DataFrame（不修改原数据）。字段不存在的规则将被跳过。"""
    result = df.copy()
    for rule in config.get("enum", []):
        if rule["column"] in result.columns:
            result = replace_enum_values(result, rule["column"], rule["mapping"])
    for rule in config.get("numeric", []):
        cols = [c for c in rule["columns"] if c in result.columns]
        if cols:
            result = format_numeric(result, cols, rule["decimals"], rule["mode"])
    for rule in config.get("date", []):
        if rule["column"] in result.columns:
            result = standardize_dates(result, rule["column"], rule["fmt"])
    for rule in config.get("string", []):
        if rule["column"] in result.columns:
            result = process_strings(result, rule["column"], rule["mode"])
    return result

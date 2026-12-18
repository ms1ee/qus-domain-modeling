"""数据格式操作、缺失值处理与格式化规则模块。"""
import json
import os
import re
import warnings

import numpy as np
import pandas as pd

DELIMITER_OPTIONS = [
    ("逗号 ,", ","),
    ("分号 ;", ";"),
    ("空格", " "),
    ("换行", "\n"),
    ("制表符", "\t"),
    ("竖线 |", "|"),
]
QUOTE_MODES = {
    "single": "单引号 'text'",
    "double": "双引号 \"text\"",
    "none": "不加文本标记",
}
NUMERIC_FORMAT_MODES = {
    "decimal": "保留指定小数位",
    "percent": "百分比格式",
    "scientific": "科学计数法",
}
DATE_FORMAT_OPTIONS = [
    ("%Y-%m-%d", "2024-01-31"),
    ("%Y/%m/%d", "2024/01/31"),
    ("%Y年%m月%d日", "2024年01月31日"),
    ("%Y%m%d", "20240131"),
    ("%d/%m/%Y", "31/01/2024"),
]
STRING_MODES = {
    "upper": "转换为大写",
    "lower": "转换为小写",
    "title": "首字母大写",
    "strip": "去除所有空格",
    "remove_special": "过滤特殊字符",
}
FILL_METHODS = {
    "mean": "均值填充（数值型）",
    "median": "中位数填充（数值型）",
    "mode": "众数填充",
    "zero": "零值填充（数值型）",
    "ffill": "前向填充",
    "bfill": "后向填充",
}


def _check_columns(df, columns):
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"字段不存在：{', '.join(str(c) for c in missing)}")


def _is_missing(value):
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _to_text(value):
    if value is None or _is_missing(value):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _quote(text, quote_mode):
    if quote_mode == "single":
        return f"'{text}'"
    if quote_mode == "double":
        return f'"{text}"'
    if quote_mode == "none":
        return text
    raise ValueError("不支持的文本标记模式。")


# ---------------------------------------------------------------- 行列转换
def row_to_column(df, key_column, value_columns, delimiter=",", connector=" ",
                  prefix="", suffix=""):
    """行转列：按关键字段聚合，将同一关键字段下的多行合并为一个单元格。

    多个值字段之间使用 connector 连接，每条记录外层加 prefix / suffix，
    各记录之间使用 delimiter 分隔。返回包含 [关键字段, 合并结果] 的 DataFrame。
    """
    if isinstance(value_columns, str):
        value_columns = [value_columns]
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    _check_columns(df, [key_column] + list(value_columns))
    if key_column in value_columns:
        raise ValueError("关键字段不能同时作为值字段。")
    items = [
        prefix + connector.join(_to_text(v) for v in row) + suffix
        for row in df[value_columns].itertuples(index=False, name=None)
    ]
    temp = pd.DataFrame({"__key__": df[key_column].values, "__item__": items})
    rows = []
    for key, group in temp.groupby("__key__", sort=False, dropna=False):
        rows.append({key_column: key, "合并结果": delimiter.join(group["__item__"])})
    return pd.DataFrame(rows, columns=[key_column, "合并结果"])


def column_to_row(df, columns, delimiter=",", connector=":", prefix="", suffix="",
                  quote_mode="none", include_labels=False):
    """列转行（逐行模式）：将每一行的选定字段合并为一个字符串。

    quote_mode 可选 single / double / none；include_labels 为 True 时，
    每个值前加入字段名和 connector（如 Name:'Alice'）。
    返回仅包含 [合并结果] 列的 DataFrame。
    """
    if isinstance(columns, str):
        columns = [columns]
    if not columns:
        raise ValueError("请至少选择一个字段。")
    _check_columns(df, columns)
    results = []
    for row in df[columns].itertuples(index=False, name=None):
        parts = []
        for col, value in zip(columns, row):
            text = _quote(_to_text(value), quote_mode)
            parts.append(f"{col}{connector}{text}" if include_labels else text)
        results.append(prefix + delimiter.join(parts) + suffix)
    return pd.DataFrame({"合并结果": results})


# ---------------------------------------------------------------- 枚举替换
def load_mapping_file(path):
    """读取枚举映射表：JSON 对象，或 CSV / Excel 文件（第一列原值，第二列替换值，首行为表头）。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or not data:
            raise ValueError("JSON 映射文件必须为非空对象。")
        return {str(k): v for k, v in data.items()}
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str)
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 .json/.csv/.xlsx/.xls 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、替换值。")
    table = table.iloc[:, :2].dropna(subset=[table.columns[0]])
    mapping = {}
    for key, value in table.itertuples(index=False, name=None):
        mapping[str(key).strip()] = value
    if not mapping:
        raise ValueError("映射表为空。")
    return mapping


def replace_enum(df, column, mapping):
    _check_columns(df, [column])
    lookup = {str(k): v for k, v in mapping.items()}
    out = df.copy()

    def repl(value):
        if _is_missing(value):
            return value
        return lookup.get(_to_text(value), value)

    out[column] = out[column].map(repl)
    return out


# ---------------------------------------------------------------- 数据格式化
def format_numeric(df, column, decimals=2, mode="decimal"):
    _check_columns(df, [column])
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError("不支持的数值格式化方式。")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 10:
        raise ValueError("小数位数必须为 0-10 之间的整数。")
    out = df.copy()
    numbers = pd.to_numeric(out[column], errors="coerce")
    result = []
    for num, orig in zip(numbers, out[column]):
        if pd.isna(num):
            result.append(orig)
        elif mode == "decimal":
            result.append(round(float(num), decimals))
        elif mode == "percent":
            result.append(f"{num * 100:.{decimals}f}%")
        else:
            result.append(f"{num:.{decimals}e}")
    out[column] = result
    return out


def standardize_dates(df, column, date_format="%Y-%m-%d"):
    _check_columns(df, [column])
    out = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(out[column], errors="coerce")
    values = []
    for p, orig in zip(parsed, out[column]):
        if pd.notna(p):
            values.append(p.strftime(date_format))
        else:
            values.append(orig)
    out[column] = values
    return out


def process_strings(df, column, mode="strip"):
    _check_columns(df, [column])
    if mode not in STRING_MODES:
        raise ValueError("不支持的字符串处理方式。")

    def convert(value):
        if _is_missing(value):
            return value
        text = str(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "strip":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^\w\s]", "", text)

    out = df.copy()
    out[column] = out[column].map(convert)
    return out


# ---------------------------------------------------------------- 缺失值
def missing_stats(df):
    """返回 (按字段统计的表, 按记录统计的 Series)。"""
    total = len(df)
    counts = df.isna().sum()
    ratios = counts.values / total if total else np.zeros(len(df.columns))
    by_field = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数量": counts.values.astype(int),
        "缺失比例": ratios,
    })
    by_record = df.isna().sum(axis=1)
    return by_field, by_record


def delete_missing(df, mode="rows", columns=None):
    """mode='rows'：删除含缺失值的记录（可限定字段）；mode='columns'：删除含缺失值的字段。"""
    if columns:
        _check_columns(df, columns)
    if mode == "rows":
        return df.dropna(subset=columns if columns else None).reset_index(drop=True)
    if mode == "columns":
        target = columns if columns else list(df.columns)
        drop_cols = [c for c in target if df[c].isna().any()]
        return df.drop(columns=drop_cols)
    raise ValueError("删除模式仅支持 rows 或 columns。")


def handle_missing_values_fill(df, column, method):
    """对指定字段的缺失值进行填充，返回填充后的 DataFrame（不修改原数据）。

    method 可选：mean、median、mode、zero、ffill、bfill。
    """
    _check_columns(df, [column])
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方式：{method}")
    out = df.copy()
    series = out[column]
    is_numeric = pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)
    if method == "mean":
        if not is_numeric:
            raise ValueError("均值填充仅适用于数值型字段。")
        out[column] = series.fillna(series.mean())
    elif method == "median":
        if not is_numeric:
            raise ValueError("中位数填充仅适用于数值型字段。")
        out[column] = series.fillna(series.median())
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用的众数，无法填充。")
        out[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        if not is_numeric:
            raise ValueError("零值填充仅适用于数值型字段。")
        out[column] = series.fillna(0)
    elif method == "ffill":
        out[column] = series.ffill()
    else:
        out[column] = series.bfill()
    return out


# ---------------------------------------------------------------- 格式化规则
def apply_format_rules(df, rules):
    """按顺序应用已配置的格式化规则。

    rule 结构：{"kind": "mapping|numeric|date|string", "column": 字段名, "params": {...}}
    """
    out = df
    for rule in rules:
        column = rule.get("column")
        kind = rule.get("kind")
        params = rule.get("params", {})
        if column not in out.columns:
            continue
        if kind == "mapping":
            out = replace_enum(out, column, params["mapping"])
        elif kind == "numeric":
            out = format_numeric(out, column, params.get("decimals", 2), params.get("mode", "decimal"))
        elif kind == "date":
            out = standardize_dates(out, column, params.get("format", "%Y-%m-%d"))
        elif kind == "string":
            out = process_strings(out, column, params.get("mode", "strip"))
        else:
            raise ValueError(f"未知的格式化规则类型：{kind}")
    return out


def describe_rule(rule):
    """返回格式化规则的中文描述。"""
    kind = rule.get("kind")
    column = rule.get("column")
    params = rule.get("params", {})
    if kind == "mapping":
        return f"{column}：枚举值替换（{len(params.get('mapping', {}))} 条映射）"
    if kind == "numeric":
        mode = NUMERIC_FORMAT_MODES.get(params.get("mode"), params.get("mode"))
        return f"{column}：数值格式化 {mode}，小数位 {params.get('decimals', 2)}"
    if kind == "date":
        return f"{column}：日期标准化为 {params.get('format')}"
    if kind == "string":
        return f"{column}：字符串处理 {STRING_MODES.get(params.get('mode'), params.get('mode'))}"
    return f"{column}：未知规则"

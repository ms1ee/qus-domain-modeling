"""数据格式操作、缺失值处理与异常值处理模块。

本模块不依赖包内的相对导入，可作为顶层模块 data_processor 直接导入，
也可作为 src.data_processor 导入。
"""
import os
import re
import warnings

import numpy as np
import pandas as pd

FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero")
_FILL_ALIASES = {
    "forward": "ffill",
    "pad": "ffill",
    "backward": "bfill",
    "backfill": "bfill",
    "constant": "zero",
    "0": "zero",
    "average": "mean",
    "avg": "mean",
}
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
NUMERIC_MODES = ("decimal", "percent", "scientific")
OUTLIER_ACTIONS = ("mark", "delete", "clip", "median", "mean")
QUOTE_MODES = ("none", "single", "double")

NUMERIC_LABELS = {"decimal": "小数位格式化", "percent": "百分比", "scientific": "科学计数法"}
STRING_LABELS = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "strip": "去除首尾空格",
    "remove_spaces": "去除所有空格",
    "filter_special": "过滤特殊字符（保留字母、数字、汉字、下划线）",
}

_WHITESPACE_RE = re.compile(r"\s+")
_NON_WORD_RE = re.compile(r"[^\w]")


# ---------------------------------------------------------------- 内部辅助

def _check_columns(df, columns):
    missing = [str(c) for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"字段不存在：{', '.join(missing)}")


def _is_numeric_column(series):
    if pd.api.types.is_bool_dtype(series):
        return False
    if pd.api.types.is_numeric_dtype(series):
        return True
    if pd.api.types.is_datetime64_any_dtype(series):
        return False
    non_null = series.dropna()
    if non_null.empty:
        return False
    converted = pd.to_numeric(non_null, errors="coerce")
    return bool(converted.notna().all())


def _numeric_series(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    if pd.api.types.is_bool_dtype(series) or not pd.api.types.is_numeric_dtype(series):
        series = pd.to_numeric(series, errors="coerce")
    return series.astype(float)


def _iqr_bounds(df, column):
    values = _numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段「{column}」不存在有效数值，无法计算四分位距。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def _zscore_values(df, column):
    values = _numeric_series(df, column)
    std = values.std()
    if pd.isna(std) or std == 0:
        return pd.Series(np.where(values.notna(), 0.0, np.nan), index=values.index)
    return (values - values.mean()) / std


def _quote(value, mode):
    text = str(value)
    if mode == "single":
        return f"'{text}'"
    if mode == "double":
        return f'"{text}"'
    return text


# ---------------------------------------------------------------- 行列转换

def row_to_column(df, key_column, value_column, delimiter=",", prefix="", suffix=""):
    """行转列：按聚合键分组，将值字段的值（加前缀/后缀）用分隔符合并为一个单元格。"""
    _check_columns(df, [key_column, value_column])
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能为同一字段。")
    work = df[[key_column, value_column]].dropna(subset=[value_column])
    rows = []
    for key, group in work.groupby(key_column, sort=False, dropna=False):
        items = [f"{prefix}{value}{suffix}" for value in group[value_column]]
        rows.append((key, delimiter.join(items)))
    return pd.DataFrame(rows, columns=[key_column, f"{value_column}_合并"])


def column_to_row(df, columns, delimiter=",", connector=":", prefix="", suffix="", quote="none"):
    """列转行（逐行模式）：每行将所选字段组合为一条文本记录。"""
    if not columns:
        raise ValueError("请至少选择一个字段。")
    _check_columns(df, columns)
    if quote not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记模式：{quote}")
    rows = []
    for row_no, record in enumerate(df[list(columns)].itertuples(index=False, name=None), start=1):
        items = []
        for col, value in zip(columns, record):
            if pd.isna(value):
                continue
            items.append(f"{prefix}{col}{connector}{_quote(value, quote)}{suffix}")
        rows.append((row_no, delimiter.join(items)))
    return pd.DataFrame(rows, columns=["行号", "行合并结果"])


# ---------------------------------------------------------------- 格式化

def load_mapping_file(path):
    """读取枚举映射表：第一行为表头，第一列为原值，第二列为新值。"""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        try:
            table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        except UnicodeDecodeError:
            table = pd.read_csv(path, dtype=str, encoding="gbk")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 .xlsx、.xls 或 .csv 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：第一列原值，第二列新值。")
    mapping = {}
    for raw_key, raw_value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(raw_key):
            continue
        mapping[str(raw_key).strip()] = "" if pd.isna(raw_value) else str(raw_value).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系。")
    return mapping


def replace_enum(df, column, mapping):
    """枚举值替换：根据映射字典替换字段中的值，未匹配的值保持不变。"""
    _check_columns(df, [column])
    if not isinstance(mapping, dict):
        raise TypeError("映射关系必须为字典类型。")

    def _lookup(value):
        if pd.isna(value):
            return value
        if value in mapping:
            return mapping[value]
        return mapping.get(str(value).strip(), value)

    out = df.copy()
    out[column] = out[column].map(_lookup)
    return out


def format_numeric(df, column, decimals=2, mode="decimal"):
    """数值格式化：decimal（小数位）、percent（百分比字符串）、scientific（科学计数法字符串）。"""
    _check_columns(df, [column])
    if mode not in NUMERIC_MODES:
        raise ValueError(f"不支持的数值格式化方式：{mode}")
    if not isinstance(decimals, int) or not 0 <= decimals <= 10:
        raise ValueError("小数位数应为 0~10 之间的整数。")
    out = df.copy()
    original = out[column]
    numeric = pd.to_numeric(original, errors="coerce")
    if mode == "decimal":
        out[column] = numeric.round(decimals).where(numeric.notna(), original)
    else:
        formatted = []
        for number, raw in zip(numeric, original):
            if pd.isna(number):
                formatted.append(raw)
            elif mode == "percent":
                formatted.append(f"{number * 100:.{decimals}f}%")
            else:
                formatted.append(f"{number:.{decimals}e}")
        out[column] = formatted
    return out


def standardize_dates(df, column, date_format="%Y-%m-%d"):
    """日期标准化：解析为日期后按目标格式输出，无法解析的值保持原样。"""
    _check_columns(df, [column])
    out = df.copy()
    original = out[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    out[column] = [
        p.strftime(date_format) if pd.notna(p) else raw
        for p, raw in zip(parsed, original)
    ]
    return out


def string_process(df, column, mode):
    """字符串处理：大小写转换、去除空格、过滤特殊字符等。"""
    _check_columns(df, [column])
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    transforms = {
        "upper": lambda t: t.upper(),
        "lower": lambda t: t.lower(),
        "title": lambda t: t.title(),
        "strip": lambda t: t.strip(),
        "remove_spaces": lambda t: _WHITESPACE_RE.sub("", t),
        "filter_special": lambda t: _NON_WORD_RE.sub("", t),
    }
    func = transforms[mode]
    out = df.copy()
    out[column] = out[column].map(lambda v: func(v) if isinstance(v, str) else v)
    return out


def describe_rule(rule):
    """返回格式化规则的中文描述。"""
    kind = rule.get("type")
    col = rule.get("column")
    if kind == "enum":
        return f"枚举值替换 [{col}]：{len(rule['mapping'])} 条映射（来源：{rule.get('source', '未知')}）"
    if kind == "numeric":
        return f"数值格式化 [{col}]：{NUMERIC_LABELS[rule['mode']]}，小数位 {rule['decimals']}"
    if kind == "date":
        return f"日期标准化 [{col}]：目标格式 {rule['format']}"
    if kind == "string":
        return f"字符串处理 [{col}]：{STRING_LABELS[rule['mode']]}"
    return f"未知规则 [{col}]"


def apply_format_rules(df, rules):
    """按顺序应用一组格式化规则，返回新的DataFrame。"""
    out = df.copy()
    for rule in rules:
        kind = rule.get("type")
        col = rule.get("column")
        if col not in out.columns:
            continue
        if kind == "enum":
            out = replace_enum(out, col, rule["mapping"])
        elif kind == "numeric":
            out = format_numeric(out, col, rule["decimals"], rule["mode"])
        elif kind == "date":
            out = standardize_dates(out, col, rule["format"])
        elif kind == "string":
            out = string_process(out, col, rule["mode"])
        else:
            raise ValueError(f"未知的格式化规则类型：{kind}")
    return out


# ---------------------------------------------------------------- 缺失值

def missing_value_statistics(df):
    """缺失值统计：字段维度与记录维度。"""
    total = len(df)
    fields = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": [int(df[c].isna().sum()) for c in df.columns],
    })
    fields["缺失比例"] = fields["缺失数"] / total if total else 0.0
    missing_per_record = df.isna().sum(axis=1)
    records_with_missing = int((missing_per_record > 0).sum())
    distribution = missing_per_record.value_counts().sort_index()
    records = pd.DataFrame({
        "缺失字段数": [int(i) for i in distribution.index],
        "记录数": [int(v) for v in distribution.values],
    })
    return {
        "fields": fields,
        "records": records,
        "total_records": total,
        "records_with_missing": records_with_missing,
    }


def delete_missing_rows(df, columns=None):
    """删除缺失值记录：columns 为空时任一字段缺失即删除，否则仅考虑指定字段。"""
    if columns:
        _check_columns(df, columns)
    subset = list(columns) if columns else None
    return df.dropna(subset=subset).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """缺失值填充。

    method: mean（均值）、median（中位数）、mode（众数）、ffill（前值填充）、
    bfill（后值填充）、zero（填充为0）。返回填充后的DataFrame副本。
    """
    _check_columns(df, [column])
    method_key = str(method).strip().lower()
    method_key = _FILL_ALIASES.get(method_key, method_key)
    if method_key not in FILL_METHODS:
        raise ValueError(f"不支持的填充方式：{method}")
    out = df.copy()
    series = out[column]
    if series.dropna().empty and method_key != "zero":
        raise ValueError(f"字段「{column}」全部为缺失值，无法使用该方式填充。")
    if method_key in ("mean", "median"):
        if not _is_numeric_column(series):
            raise ValueError("该字段不是数值型字段，无法使用均值或中位数填充。")
        numeric = _numeric_series(df, column)
        value = numeric.mean() if method_key == "mean" else numeric.median()
        if pd.isna(value):
            raise ValueError("该字段没有有效数值，无法计算填充值。")
        out[column] = series.fillna(value)
    elif method_key == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段无法计算众数。")
        out[column] = series.fillna(modes.iloc[0])
    elif method_key == "ffill":
        out[column] = series.ffill()
    elif method_key == "bfill":
        out[column] = series.bfill()
    else:
        out[column] = series.fillna(0)
    return out


# ---------------------------------------------------------------- 异常值与标准化

def add_zscore_column(df, column):
    """Z-score标准化：新增 {字段}_zscore 列。"""
    _check_columns(df, [column])
    out = df.copy()
    out[f"{column}_zscore"] = _zscore_values(df, column).values
    return out


def handle_outliers(df, column, action):
    """IQR异常值处理。

    action: mark（新增异常标记列）、delete（删除异常记录）、clip（截尾至上下界）、
    median（替换为非异常值中位数）、mean（替换为非异常值均值）。
    """
    _check_columns(df, [column])
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}")
    lower, upper = _iqr_bounds(df, column)
    numeric = _numeric_series(df, column)
    mask = ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool).values
    out = df.copy()
    if action == "mark":
        out[f"{column}_异常标记"] = mask
        return out
    if action == "delete":
        return out[~mask].reset_index(drop=True)
    if action == "clip":
        out[column] = numeric.clip(lower, upper)
        return out
    normal = numeric[~mask].dropna()
    if normal.empty:
        raise ValueError("去除异常值后没有可用数据，无法计算替换值。")
    fill_value = normal.median() if action == "median" else normal.mean()
    out.loc[mask, column] = fill_value
    return out

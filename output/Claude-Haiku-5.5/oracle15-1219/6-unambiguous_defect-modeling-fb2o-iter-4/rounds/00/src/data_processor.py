"""数据格式操作与数据清洗处理模块：缺失值处理、枚举替换、数值/日期/字符串格式化、行列转换。"""
import os
import re
import warnings
from dataclasses import dataclass

import pandas as pd

from data_io import infer_field_type

FILL_METHODS = {
    "mean": "均值填充（数值型）",
    "median": "中位数填充（数值型）",
    "mode": "众数填充",
    "zero": "0 填充",
    "ffill": "前向填充",
    "bfill": "后向填充",
    "drop": "删除该字段缺失的记录",
}
NUMBER_FORMATS = {
    "decimal": "保留指定小数位",
    "percent": "百分比格式（如 12.35%）",
    "scientific": "科学计数法",
}
STRING_MODES = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "strip": "去除首尾空格",
    "remove_spaces": "去除所有空格",
    "filter_special": "过滤特殊字符（保留中英文和数字）",
}
DELIMITER_OPTIONS = {
    "auto": "自动识别（逗号/分号/空格/制表符）",
    "comma": "逗号 ,",
    "semicolon": "分号 ;",
    "space": "空格",
    "tab": "制表符",
}
QUOTE_MODES = {
    "none": "不添加文本标识",
    "double": "全部使用双引号包裹",
    "single": "全部使用单引号包裹",
    "minimal": "仅在包含分隔符或引号时使用双引号包裹",
}

_DELIMITER_CHARS = {"comma": ",", "semicolon": ";", "space": " ", "tab": "\t"}
_STRING_FUNCS = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "title": lambda s: s.title(),
    "strip": lambda s: s.strip(),
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "filter_special": lambda s: re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", s),
}


@dataclass
class FormattingRule:
    decimal_places: int = 2
    number_format: str = "decimal"
    date_format: str = "%Y-%m-%d"
    string_mode: str = "strip"


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _to_text(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


# ---------------------------------------------------------------- 缺失值处理

def missing_by_field(df):
    """按字段统计缺失数与缺失率。"""
    total = len(df)
    rows = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        rows.append({
            "字段": str(column),
            "缺失数": missing,
            "缺失率": (missing / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段", "缺失数", "缺失率"])


def missing_by_record(df):
    """按记录统计含缺失值的记录数量与比例。"""
    total = len(df)
    mask = df.isna().any(axis=1) if total else pd.Series([], dtype=bool)
    with_missing = int(mask.sum())
    return {
        "记录总数": total,
        "含缺失记录数": with_missing,
        "完整记录数": total - with_missing,
        "含缺失记录比例": (with_missing / total) if total else 0.0,
    }


def delete_missing_rows(df, columns=None):
    """删除含缺失值的记录；columns 为 None 时检查全部字段。"""
    if columns is not None:
        for column in columns:
            _check_column(df, column)
    return df.dropna(subset=columns).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """对指定字段按方法处理缺失值，返回新的 DataFrame。
    method 取值: mean / median / mode / zero / ffill / bfill / drop。
    """
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的缺失值处理方法：{method}。")
    result = df.copy()
    if method == "drop":
        return result.dropna(subset=[column]).reset_index(drop=True)
    series = result[column]
    if method in ("mean", "median"):
        numeric = pd.to_numeric(series, errors="coerce")
        if numeric.notna().sum() == 0:
            raise ValueError("该字段没有有效数值，无法计算均值或中位数。")
        fill_value = numeric.mean() if method == "mean" else numeric.median()
        result[column] = numeric.fillna(fill_value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用于填充的众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    return result


def fill_missing_constant(df, column, value_text):
    """使用用户指定的常量填充缺失值；数值字段要求填充值为数字。"""
    _check_column(df, column)
    result = df.copy()
    value = value_text
    if pd.api.types.is_numeric_dtype(result[column]):
        try:
            value = float(value_text)
        except ValueError:
            raise ValueError("数值字段的填充值必须为数字。")
    result[column] = result[column].fillna(value)
    return result


# ---------------------------------------------------------------- 枚举替换

def _read_table_any_encoding(path):
    last_error = None
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, dtype=str, encoding=encoding)
        except UnicodeDecodeError as exc:
            last_error = exc
    raise ValueError(f"无法识别映射表编码：{last_error}")


def load_mapping_table(path):
    """读取映射表（CSV/Excel），第一列为原值，第二列为新值，首行视为表头。返回字典。"""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    elif ext == ".csv":
        table = _read_table_any_encoding(path)
    else:
        raise ValueError("映射表仅支持 CSV 或 Excel 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（第一列原值，第二列新值）。")
    mapping = {}
    for old, new in table.iloc[:, :2].itertuples(index=False, name=None):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射条目。")
    return mapping


def replace_enum_values(df, column, mapping):
    """按映射表替换枚举值，返回 (新DataFrame, 被替换的单元格数量)。"""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射表为空。")
    result = df.copy()
    original = result[column]
    changed = int(sum(1 for v in original
                      if not pd.isna(v) and _to_text(v).strip() in mapping))

    def _replace(value):
        if pd.isna(value):
            return value
        key = _to_text(value).strip()
        return mapping.get(key, value)

    result[column] = original.map(_replace)
    return result, changed


# ---------------------------------------------------------------- 格式化

def format_numeric(df, column, decimals=2, number_format="decimal"):
    """数值格式化：小数位、百分比或科学计数法。"""
    _check_column(df, column)
    if number_format not in NUMBER_FORMATS:
        raise ValueError("不支持的数值格式。")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数。")
    result = df.copy()
    numeric = pd.to_numeric(result[column], errors="coerce")
    if number_format == "decimal":
        result[column] = numeric.round(decimals)
    elif number_format == "percent":
        result[column] = numeric.map(
            lambda x: None if pd.isna(x) else f"{x * 100:.{decimals}f}%")
    else:
        result[column] = numeric.map(
            lambda x: None if pd.isna(x) else f"{x:.{decimals}e}")
    return result


def standardize_dates(df, column, date_format="%Y-%m-%d"):
    """日期标准化：解析后按指定格式输出（默认 ISO 8601 日期）；无法解析的值保持原样。"""
    _check_column(df, column)
    try:
        datetime_sample = pd.Timestamp(2024, 1, 2, 3, 4, 5)
        datetime_sample.strftime(date_format)
    except (ValueError, TypeError):
        raise ValueError("日期格式字符串无效。")
    result = df.copy()
    original = result[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    result[column] = formatted.where(parsed.notna(), original)
    return result


def process_strings(df, column, mode):
    """字符串处理：大小写转换、去空格、特殊字符过滤。"""
    _check_column(df, column)
    if mode not in _STRING_FUNCS:
        raise ValueError("不支持的字符串处理模式。")
    func = _STRING_FUNCS[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


def apply_formatting(df, rule):
    """按格式化规则批量处理：数值型字段格式化、日期型字段标准化、分类型字段字符串处理。"""
    result = df.copy()
    for column in list(result.columns):
        dtype = infer_field_type(result[column])
        if dtype == "numerical":
            result = format_numeric(result, column, rule.decimal_places, rule.number_format)
        elif dtype == "date":
            result = standardize_dates(result, column, rule.date_format)
        elif rule.string_mode:
            result = process_strings(result, column, rule.string_mode)
    return result


# ---------------------------------------------------------------- 行列转换

def _normalize(text):
    return (text.replace("，", ",").replace("；", ";").replace("\u3000", " "))


def detect_delimiter(series):
    """自动识别字段中最常见的分隔符，返回 comma/semicolon/space/tab 之一，无法识别返回 None。"""
    counts = {key: 0 for key in _DELIMITER_CHARS}
    for value in series.dropna().astype(str).head(500):
        text = _normalize(value)
        for key, char in _DELIMITER_CHARS.items():
            counts[key] += text.count(char)
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else None


def _split_text(value, key):
    if pd.isna(value):
        return []
    text = _normalize(_to_text(value))
    if key is None:
        parts = [text]
    elif key == "space":
        parts = text.split()
    else:
        parts = text.split(_DELIMITER_CHARS[key])
    return [p.strip() for p in parts if p.strip()]


def apply_text_quote(token, mode):
    """文本标记：按模式为单个值添加引号。"""
    if mode == "double":
        return '"' + token.replace('"', '""') + '"'
    if mode == "single":
        return "'" + token.replace("'", "''") + "'"
    if mode == "minimal":
        if any(ch in token for ch in ',;\t"\'') or " " in token:
            return '"' + token.replace('"', '""') + '"'
    return token


def rows_to_columns(df, key_column, value_columns, connector=", ", prefix="", suffix=""):
    """行转列：按关键字段聚合，将各值字段的多行取值以连接符合并为一个单元格。"""
    _check_column(df, key_column)
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    for column in value_columns:
        _check_column(df, column)
    if key_column in value_columns:
        raise ValueError("聚合关键字段不能同时作为值字段。")

    def _join(series):
        items = [f"{prefix}{_to_text(v)}{suffix}" for v in series if not pd.isna(v)]
        return connector.join(items)

    grouped = df.groupby(key_column, sort=False, dropna=False)
    result = grouped[list(value_columns)].agg(_join).reset_index()
    return result


def columns_to_rows(df, column, delimiter="auto", prefix="", suffix="",
                    quote_mode="none", keep_columns=None):
    """列转行：将字段中的多值按分隔符拆分为多行，其他字段随之复制。"""
    _check_column(df, column)
    if delimiter != "auto" and delimiter not in DELIMITER_OPTIONS:
        raise ValueError("不支持的分隔符选项。")
    if quote_mode not in QUOTE_MODES:
        raise ValueError("不支持的文本标记模式。")
    key = detect_delimiter(df[column]) if delimiter == "auto" else (
        None if delimiter == "none" else delimiter)
    keep = [c for c in df.columns if c != column] if keep_columns is None else list(keep_columns)
    for c in keep:
        _check_column(df, c)
    rows = []
    for _, row in df.iterrows():
        for token in _split_text(row[column], key):
            item = {c: row[c] for c in keep}
            item[column] = f"{prefix}{apply_text_quote(token, quote_mode)}{suffix}"
            rows.append(item)
    return pd.DataFrame(rows, columns=keep + [column])

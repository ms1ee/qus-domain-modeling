"""数据格式操作与数据内容清洗模块。"""

import os
import re
import warnings

import numpy as np
import pandas as pd

import analysis

FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
NUMERIC_FORMAT_MODES = ("decimal", "percent", "scientific")
CASE_MODES = ("none", "upper", "lower", "title")
OUTLIER_ACTIONS = ("mark", "clip", "null")
DELIMITER_SYMBOLS = {"comma": ",", "semicolon": ";", "space": " ", "tab": "\t"}
DELIMITER_CANDIDATES = (",", ";", " ", "\t")
QUOTE_STYLES = ("none", "double", "single", "backtick", "minimal")
_QUOTE_CHARS = {"double": '"', "single": "'", "backtick": "`"}
_MINIMAL_QUOTE_TRIGGERS = (",", ";", "\t", '"', "'", "`", " ")
ISO_DATE_PATTERN = "%Y-%m-%d"
MAPPING_EXTENSIONS = (".csv", ".xlsx", ".xls")


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _is_numeric(series):
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def is_numeric_like(series) -> bool:
    """判断字段是否为数值型（数值 dtype，或绝大部分非空值可被解析为数字）。"""
    if _is_numeric(series):
        return True
    if pd.api.types.is_datetime64_any_dtype(series) or pd.api.types.is_bool_dtype(series):
        return False
    non_null = series.dropna()
    if non_null.empty:
        return False
    converted = pd.to_numeric(non_null.astype(str).str.strip(), errors="coerce")
    return bool(converted.notna().mean() >= 0.9)


def _parse_dates(series):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return pd.to_datetime(series, errors="coerce", format="mixed")
        except (TypeError, ValueError):
            return pd.to_datetime(series, errors="coerce")


# ---------------------------------------------------------------- 缺失值处理

def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """使用指定方法填充字段缺失值，返回新的 DataFrame。"""
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}，可选：{', '.join(FILL_METHODS)}")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median"):
        if not _is_numeric(series):
            raise ValueError("均值/中位数填充仅适用于数值字段。")
        value = series.mean() if method == "mean" else series.median()
        if pd.isna(value):
            raise ValueError("该字段没有可用于计算的数值。")
        result[column] = series.fillna(value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用的众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        if not _is_numeric(series):
            raise ValueError("填充 0 仅适用于数值字段，可改用常数填充。")
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    else:
        result[column] = series.bfill()
    return result


def handle_missing_values_constant(df, column, value) -> pd.DataFrame:
    """使用用户指定的常数填充字段缺失值。"""
    _check_column(df, column)
    result = df.copy()
    fill = value
    if _is_numeric(result[column]):
        try:
            fill = float(value)
        except (TypeError, ValueError):
            raise ValueError("数值字段的填充值必须是数字。")
    result[column] = result[column].fillna(fill)
    return result


def handle_missing_values_delete(df, column=None) -> pd.DataFrame:
    """删除缺失记录；column 为 None 时依据全部字段判断。"""
    if column is not None:
        _check_column(df, column)
        return df.dropna(subset=[column]).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


def missing_statistics(df) -> dict:
    """按字段与记录维度统计缺失情况。"""
    total = len(df)
    counts = [int(df[c].isna().sum()) for c in df.columns]
    rates = [count / total if total else 0.0 for count in counts]
    fields = pd.DataFrame({"字段名": [str(c) for c in df.columns],
                           "缺失数量": counts, "缺失率": rates})
    records_with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "fields": fields,
        "total_records": total,
        "records_with_missing": records_with_missing,
        "record_missing_rate": records_with_missing / total if total else 0.0,
    }


# ---------------------------------------------------------------- 异常值处理

def handle_outliers(df, column, mask, action, lower=None, upper=None) -> pd.DataFrame:
    """对异常值进行处理：mark 标记、clip 截断到边界、null 替换为缺失值。"""
    _check_column(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}")
    mask = pd.Series(mask).reindex(df.index).fillna(False).astype(bool)
    result = df.copy()
    if action == "mark":
        result[f"{column}_是否异常"] = mask
    elif action == "null":
        values = pd.to_numeric(result[column], errors="coerce")
        values[mask] = np.nan
        result[column] = values
    else:
        if lower is None or upper is None:
            raise ValueError("截断处理需要提供上下界。")
        result[column] = pd.to_numeric(result[column], errors="coerce").clip(lower=lower, upper=upper)
    return result


def add_zscore_column(df, column) -> pd.DataFrame:
    """新增 Z-score 标准化列（字段名_zscore）。"""
    _check_column(df, column)
    result = df.copy()
    result[f"{column}_zscore"] = analysis.zscore_values(df, column)
    return result


# ---------------------------------------------------------------- 格式化

def replace_enum_values(df, column, mapping) -> pd.DataFrame:
    """枚举值替换：mapping 为 {原值: 新值}，按字符串匹配。"""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射关系为空。")
    str_mapping = {str(k): v for k, v in mapping.items()}

    def lookup(value):
        if pd.isna(value):
            return value
        candidates = [str(value)]
        if isinstance(value, float) and value.is_integer():
            candidates.append(str(int(value)))
        for key in candidates:
            if key in str_mapping:
                return str_mapping[key]
        return value

    result = df.copy()
    result[column] = result[column].map(lookup)
    return result


def load_mapping_table(path) -> dict:
    """读取映射文件（CSV/Excel），首行为表头，第 1 列为原值，第 2 列为新值。"""
    if not path or not os.path.isfile(path):
        raise ValueError(f"映射文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in MAPPING_EXTENSIONS:
        raise ValueError("映射文件仅支持 CSV、XLSX 或 XLS 格式。")
    try:
        if ext == ".csv":
            table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        else:
            table = pd.read_excel(path, dtype=str,
                                  engine="openpyxl" if ext == ".xlsx" else None)
    except ImportError:
        raise ValueError("读取 .xls 映射文件需要 xlrd 库，请改用 CSV 或 XLSX 格式。")
    except Exception as exc:
        raise ValueError(f"无法读取映射文件：{exc}")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、新值）。")
    mapping = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise ValueError("映射文件中没有有效的映射关系。")
    return mapping


def format_numeric(df, column, decimals=2, mode="decimal") -> pd.DataFrame:
    """数值格式化：decimal（小数位）、percent（百分比）、scientific（科学计数法）。"""
    _check_column(df, column)
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError(f"不支持的数值格式类型：{mode}")
    if not isinstance(decimals, int) or not 0 <= decimals <= 10:
        raise ValueError("小数位数必须是 0-10 之间的整数。")
    if not is_numeric_like(df[column]):
        raise ValueError(f"字段 {column} 不是数值字段，无法进行数值格式化。")
    values = pd.to_numeric(df[column], errors="coerce")

    def fmt(value):
        if pd.isna(value):
            return value
        if mode == "decimal":
            return round(float(value), decimals)
        if mode == "percent":
            return f"{float(value) * 100:.{decimals}f}%"
        return f"{float(value):.{decimals}e}"

    result = df.copy()
    result[column] = values.map(fmt)
    return result


def standardize_dates(df, column, date_format="ISO") -> pd.DataFrame:
    """日期标准化：date_format 为 'ISO' 或自定义 strftime 格式。无法识别的值保持原样。"""
    _check_column(df, column)
    pattern = ISO_DATE_PATTERN if str(date_format).upper() == "ISO" else str(date_format)
    if not pattern.strip():
        raise ValueError("日期格式不能为空。")
    try:
        pd.Timestamp(2000, 1, 1).strftime(pattern)
    except ValueError:
        raise ValueError(f"无效的日期格式：{pattern}")
    original = df[column]
    parsed = _parse_dates(original)
    if parsed.notna().sum() == 0:
        raise ValueError(f"字段 {column} 中无法识别出任何日期。")
    formatted = parsed.dt.strftime(pattern)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), original)
    return result


def process_strings(df, column, case="none", remove_spaces=False, filter_special=False) -> pd.DataFrame:
    """字符串处理：大小写转换、删除空白字符、过滤特殊字符。"""
    _check_column(df, column)
    if case not in CASE_MODES:
        raise ValueError(f"不支持的大小写转换方式：{case}")

    def transform(value):
        if pd.isna(value):
            return value
        text = str(value)
        if filter_special:
            text = re.sub(r"[^\w\s]", "", text)
        if remove_spaces:
            text = re.sub(r"\s+", "", text)
        if case == "upper":
            text = text.upper()
        elif case == "lower":
            text = text.lower()
        elif case == "title":
            text = text.title()
        return text

    result = df.copy()
    result[column] = result[column].map(transform)
    return result


def apply_formatting_rules(df, rules) -> pd.DataFrame:
    """按顺序应用已配置的格式化规则。字段不存在的规则会被跳过。"""
    result = df
    for rule in rules:
        column = rule.get("column")
        if column not in result.columns:
            continue
        kind = rule.get("type")
        if kind == "enum":
            result = replace_enum_values(result, column, rule["mapping"])
        elif kind == "numeric":
            result = format_numeric(result, column, rule["decimals"], rule["mode"])
        elif kind == "date":
            result = standardize_dates(result, column, rule["date_format"])
        elif kind == "string":
            result = process_strings(result, column, rule["case"],
                                     rule["remove_spaces"], rule["filter_special"])
        else:
            raise ValueError(f"未知的格式化规则类型：{kind}")
    return result


def describe_rule(rule) -> str:
    """生成格式化规则的中文描述。"""
    kind = rule.get("type")
    column = rule.get("column")
    if kind == "enum":
        return f"枚举值替换[{column}]，共 {len(rule['mapping'])} 条映射"
    if kind == "numeric":
        mode_names = {"decimal": "小数位", "percent": "百分比", "scientific": "科学计数法"}
        return f"数值格式化[{column}]：{mode_names.get(rule['mode'], rule['mode'])}，{rule['decimals']} 位小数"
    if kind == "date":
        return f"日期标准化[{column}]：{rule['date_format']}"
    if kind == "string":
        parts = [f"大小写={rule['case']}"]
        if rule["remove_spaces"]:
            parts.append("删除空白")
        if rule["filter_special"]:
            parts.append("过滤特殊字符")
        return f"字符串处理[{column}]：" + "，".join(parts)
    return f"未知规则[{column}]"


# ---------------------------------------------------------------- 行列转换

def row_to_column(df, key_field, value_field, connector=",", prefix="", suffix="") -> pd.DataFrame:
    """行转列（聚合）：按关键字段分组，将值字段的多行值用连接符合并为一个单元格。"""
    _check_column(df, key_field)
    _check_column(df, value_field)
    if key_field == value_field:
        raise ValueError("关键字段与值字段不能相同。")
    valid = df[[key_field, value_field]].dropna(subset=[key_field])

    def join_values(values):
        parts = [f"{prefix}{v}{suffix}" for v in values.dropna()]
        return connector.join(parts)

    grouped = valid.groupby(key_field, sort=False)[value_field].apply(join_values)
    result = grouped.reset_index()
    result.columns = [key_field, value_field]
    return result


def detect_delimiter(series) -> str:
    """自动识别字段中最常见的分隔符（逗号/分号/空格/Tab）。"""
    counts = {symbol: 0 for symbol in DELIMITER_CANDIDATES}
    for value in series.dropna().astype(str):
        for symbol in counts:
            counts[symbol] += value.count(symbol)
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else ","


def _resolve_delimiter(series, delimiter):
    if delimiter in (None, "", "auto"):
        return detect_delimiter(series)
    if delimiter in DELIMITER_SYMBOLS:
        return DELIMITER_SYMBOLS[delimiter]
    if delimiter in DELIMITER_CANDIDATES:
        return delimiter
    raise ValueError(f"不支持的分隔符：{delimiter}")


def apply_text_marking(text, quote_style="none") -> str:
    """文本标记：none/double/single/backtick/minimal（仅含特殊字符时加双引号）。"""
    if quote_style not in QUOTE_STYLES:
        raise ValueError(f"不支持的文本标记方式：{quote_style}")
    if quote_style == "none":
        return text
    if quote_style == "minimal":
        if not any(ch in text for ch in _MINIMAL_QUOTE_TRIGGERS):
            return text
        return '"' + text.replace('"', '""') + '"'
    quote = _QUOTE_CHARS[quote_style]
    return quote + text.replace(quote, quote * 2) + quote


def column_to_row(df, column, delimiter="auto", connector=None, prefix="",
                  suffix="", quote_style="none") -> pd.DataFrame:
    """列转行：按分隔符拆分单元格，每个拆分结果生成一行。

    connector 不为 None 时，额外生成“字段_合并”列，将同一原始记录拆分出的全部项用连接符合并。
    """
    _check_column(df, column)
    symbol = _resolve_delimiter(df[column], delimiter)
    joined_column = f"{column}_合并"
    columns = list(df.columns) + ([joined_column] if connector is not None else [])
    records = []
    for _, row in df.iterrows():
        raw = row[column]
        pieces = []
        if not pd.isna(raw):
            text = str(raw)
            parts = text.split() if symbol == " " else [p.strip() for p in text.split(symbol)]
            pieces = [p for p in parts if p != ""]
        if not pieces:
            record = row.to_dict()
            if connector is not None:
                record[joined_column] = raw
            records.append(record)
            continue
        transformed = [prefix + apply_text_marking(p, quote_style) + suffix for p in pieces]
        joined = connector.join(transformed) if connector is not None else None
        for item in transformed:
            record = row.to_dict()
            record[column] = item
            if connector is not None:
                record[joined_column] = joined
            records.append(record)
    return pd.DataFrame(records, columns=columns)

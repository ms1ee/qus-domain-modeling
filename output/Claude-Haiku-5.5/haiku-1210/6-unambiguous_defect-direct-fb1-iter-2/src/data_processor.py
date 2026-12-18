"""数据格式操作（行列转换、格式化、字符串处理）与缺失值处理模块。"""

import datetime as _dt
import os
import re
import warnings

import pandas as pd

FILL_METHODS = {
    "mean": "均值填充",
    "median": "中位数填充",
    "mode": "众数填充",
    "ffill": "前向填充",
    "bfill": "后向填充",
    "zero": "填充为0",
}

QUOTE_MODES = {
    "none": "不加引号",
    "double": "双引号包裹",
    "single": "单引号包裹",
    "minimal": "仅含特殊字符时使用双引号",
    "nonnumeric": "非数值内容使用双引号",
}

DELIMITER_OPTIONS = {",": "逗号", ";": "分号", " ": "空格", "\t": "制表符"}

NUMERIC_FORMAT_MODES = {
    "fixed": "固定小数位",
    "percent": "百分比",
    "scientific": "科学计数法",
}

DATE_FORMAT_PRESETS = {
    "iso_date": "ISO 8601 日期（%Y-%m-%d）",
    "iso_datetime": "ISO 8601 日期时间（%Y-%m-%dT%H:%M:%S）",
    "slash_date": "斜杠日期（%Y/%m/%d）",
    "cn_date": "中文日期（%Y年%m月%d日）",
}
DATE_FORMAT_VALUES = {
    "iso_date": "%Y-%m-%d",
    "iso_datetime": "%Y-%m-%dT%H:%M:%S",
    "slash_date": "%Y/%m/%d",
    "cn_date": "%Y年%m月%d日",
}

STRING_MODES = {
    "upper": "转换为大写",
    "lower": "转换为小写",
    "title": "首字母大写",
    "trim": "去除首尾空格并压缩中间空格",
    "remove_spaces": "去除所有空白字符",
    "remove_special": "过滤特殊字符（保留字母、数字、汉字、下划线与空格）",
}

RULE_TYPES = {
    "enum": "枚举值替换",
    "numeric": "数值格式化",
    "date": "日期标准化",
    "string": "字符串处理",
}


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _check_pair(df, key_column, value_column):
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("键字段与值字段不能相同。")


def _to_numeric_series(series):
    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.notna().sum() == 0:
        raise ValueError("该字段不包含可用的数值数据。")
    return numeric


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """使用指定方法填充字段中的缺失值，返回填充后的 DataFrame（不修改原数据）。

    method 取值：mean（均值）、median（中位数）、mode（众数）、
    ffill（前向填充）、bfill（后向填充）、zero（填充为0）。
    """
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}")

    result = df.copy()
    series = result[column]

    if method in ("mean", "median"):
        numeric = _to_numeric_series(series)
        fill_value = numeric.mean() if method == "mean" else numeric.median()
        base = series if pd.api.types.is_numeric_dtype(series) else numeric
        result[column] = base.fillna(fill_value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段全部为缺失值，无法计算众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    elif method == "zero":
        fill_value = 0 if pd.api.types.is_numeric_dtype(series) else "0"
        result[column] = series.fillna(fill_value)
    return result


def missing_statistics(df):
    """缺失值统计：按字段维度与记录维度分别统计。"""
    total_rows = len(df)
    field_table = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": [int(v) for v in df.isna().sum().values],
        "缺失比例": [float(v) for v in df.isna().mean().values],
    })
    row_missing = df.isna().sum(axis=1)
    with_missing = int((row_missing > 0).sum())
    record_summary = {
        "总记录数": total_rows,
        "完整记录数": int((row_missing == 0).sum()),
        "含缺失值记录数": with_missing,
        "含缺失值记录比例": float(with_missing / total_rows) if total_rows else 0.0,
    }
    return {"field": field_table, "record": record_summary}


def delete_missing(df, column=None, how="any"):
    """删除缺失值记录。column 为 None 时针对所有字段；how 取 any 或 all。"""
    if how not in ("any", "all"):
        raise ValueError("删除方式必须为 any 或 all。")
    if column is not None:
        _check_column(df, column)
        return df.dropna(subset=[column], how=how).reset_index(drop=True)
    return df.dropna(how=how).reset_index(drop=True)


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def row_to_column_join(df, key_column, value_column, connector="", prefix="", suffix=""):
    """行转列（连接模式）：按键字段聚合，同一键的值用连接符合并为一个单元格。"""
    _check_pair(df, key_column, value_column)
    work = df[[key_column, value_column]].dropna(subset=[key_column, value_column])
    if work.empty:
        raise ValueError("没有可用于转换的有效数据。")

    def _join(values):
        return connector.join(f"{prefix}{v}{suffix}" for v in values.astype(str))

    grouped = work.groupby(key_column, sort=False)[value_column].apply(_join).reset_index()
    grouped.columns = [key_column, f"{value_column}_合并"]
    return grouped


def row_to_column_wide(df, key_column, value_column):
    """行转列（透视模式）：同一键的多个值依次展开为 值字段_1、值字段_2 ... 列。"""
    _check_pair(df, key_column, value_column)
    work = df[[key_column, value_column]].dropna(subset=[key_column, value_column]).copy()
    if work.empty:
        raise ValueError("没有可用于转换的有效数据。")
    work["_序号"] = work.groupby(key_column, sort=False).cumcount() + 1
    wide = work.pivot(index=key_column, columns="_序号", values=value_column)
    wide.columns = [f"{value_column}_{int(c)}" for c in wide.columns]
    return wide.reset_index()


def _split_text(text, delimiter):
    parts = text.split() if delimiter == " " else text.split(delimiter)
    return [p.strip() for p in parts if p.strip() != ""]


def detect_delimiter(series):
    """自动识别字段中最常见的分隔符（逗号/分号/空格/制表符），无法识别时返回 None。"""
    counts = {d: 0 for d in DELIMITER_OPTIONS}
    for value in series.dropna().astype(str).head(500):
        for delimiter in counts:
            counts[delimiter] += value.count(delimiter)
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else None


def _quote_text(text, mode):
    if mode == "none":
        return text
    if mode == "double":
        return '"' + text.replace('"', '""') + '"'
    if mode == "single":
        return "'" + text.replace("'", "''") + "'"
    if mode == "minimal":
        if re.search(r"[,;\t\"'\s]", text):
            return _quote_text(text, "double")
        return text
    if mode == "nonnumeric":
        try:
            float(text)
            return text
        except ValueError:
            return _quote_text(text, "double")
    raise ValueError(f"不支持的引号模式：{mode}")


def column_to_row(df, column, delimiter=None, prefix="", suffix="", connector="", quote_mode="none"):
    """列转行（逐行模式）：按分隔符拆分字段内容，每个元素生成一行。

    输出值的构成为：prefix + connector + 引号处理后的元素 + suffix。
    delimiter 为 None 时自动识别分隔符。
    """
    _check_column(df, column)
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的引号模式：{quote_mode}")
    if delimiter is None:
        delimiter = detect_delimiter(df[column]) or ","
    if delimiter not in DELIMITER_OPTIONS:
        raise ValueError(f"不支持的分隔符：{delimiter!r}")

    rows = []
    for record in df.to_dict("records"):
        value = record[column]
        if pd.isna(value):
            continue
        for item in _split_text(str(value), delimiter):
            new_record = dict(record)
            new_record[column] = f"{prefix}{connector}{_quote_text(item, quote_mode)}{suffix}"
            rows.append(new_record)
    return pd.DataFrame(rows, columns=df.columns)


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def _read_csv_any(path):
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, dtype=str, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("无法识别映射文件编码，请使用 UTF-8 或 GBK 编码。")


def load_mapping_table(path):
    """读取枚举值映射表（第一列为原值，第二列为新值），返回 {原值: 新值} 字典。"""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = _read_csv_any(path)
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 csv、xlsx、xls 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、新值。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = None if pd.isna(new) else str(new)
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系。")
    return mapping


def replace_enum_values(df, column, mapping, keep_unmatched=True):
    """枚举值替换：依据映射表替换字段值；未匹配值保留或置空。"""
    _check_column(df, column)

    def _map(value):
        if pd.isna(value):
            return value
        key = str(value).strip()
        if key in mapping:
            return mapping[key]
        return value if keep_unmatched else None

    result = df.copy()
    result[column] = df[column].map(_map)
    return result


def format_numeric(df, column, decimals=2, mode="fixed"):
    """数值格式化：固定小数位（数值）、百分比或科学计数法（字符串）。"""
    _check_column(df, column)
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError(f"不支持的数值格式：{mode}")
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为非负整数。")
    numeric = _to_numeric_series(df[column])
    result = df.copy()
    if mode == "fixed":
        result[column] = numeric.round(decimals)
    elif mode == "percent":
        result[column] = numeric.map(
            lambda x: None if pd.isna(x) else f"{x * 100:.{decimals}f}%")
    else:
        result[column] = numeric.map(
            lambda x: None if pd.isna(x) else f"{x:.{decimals}e}")
    return result


def standardize_dates(df, column, fmt="%Y-%m-%d"):
    """日期标准化：将字段统一输出为指定格式（如 ISO 8601 或自定义格式）。"""
    _check_column(df, column)
    try:
        _dt.datetime(2000, 1, 1).strftime(fmt)
    except ValueError as exc:
        raise ValueError(f"无效的日期格式：{fmt}") from exc
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    if df[column].notna().sum() > 0 and parsed.notna().sum() == 0:
        raise ValueError("该字段无法识别为日期类型。")
    result = df.copy()
    result[column] = parsed.map(lambda t: None if pd.isna(t) else t.strftime(fmt))
    return result


def _string_transform(text, mode):
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "trim":
        return re.sub(r"\s+", " ", text).strip()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", text)
    if mode == "remove_special":
        return re.sub(r"[^\w\s\u4e00-\u9fff]", "", text)
    raise ValueError(f"不支持的字符串处理方式：{mode}")


def process_strings(df, column, mode):
    """字符串处理：大小写转换、空格清理、特殊字符过滤。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    result = df.copy()
    result[column] = df[column].map(
        lambda v: v if pd.isna(v) else _string_transform(str(v), mode))
    return result


def apply_format_rules(df, rules):
    """依次应用格式规则列表。每条规则为字典，包含 type 及对应参数：

    - {"type": "enum", "column", "mapping", "keep_unmatched"}
    - {"type": "numeric", "column", "mode", "decimals"}
    - {"type": "date", "column", "fmt"}
    - {"type": "string", "column", "mode"}
    """
    result = df.copy()
    for rule in rules:
        kind = rule.get("type")
        column = rule.get("column")
        if kind == "enum":
            result = replace_enum_values(result, column, rule["mapping"],
                                         rule.get("keep_unmatched", True))
        elif kind == "numeric":
            result = format_numeric(result, column, rule.get("decimals", 2),
                                    rule.get("mode", "fixed"))
        elif kind == "date":
            result = standardize_dates(result, column, rule.get("fmt", "%Y-%m-%d"))
        elif kind == "string":
            result = process_strings(result, column, rule["mode"])
        else:
            raise ValueError(f"未知的格式规则类型：{kind}")
    return result

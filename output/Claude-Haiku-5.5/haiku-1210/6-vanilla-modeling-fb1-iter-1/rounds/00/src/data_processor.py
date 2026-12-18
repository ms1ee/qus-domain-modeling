"""数据格式操作与数据清洗相关的数据处理函数。"""
import datetime as _dt
import os
import re
import warnings

import pandas as pd

FILL_STAT_METHODS = ("mean", "median", "mode")
DELIMITER_MAP = {"逗号": ",", "分号": ";", "空格": " ", "制表符": "\t"}
CANDIDATE_DELIMITERS = [",", ";", " ", "\t"]
TEXT_MARK_MAP = {"none": "", "single": "'", "double": '"'}
NUMERIC_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "remove_special")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")


def _is_numeric(series):
    return pd.api.types.is_numeric_dtype(series)


def _parse_custom_fill(series, text):
    if _is_numeric(series):
        try:
            return float(text)
        except (TypeError, ValueError):
            raise ValueError("自定义填充值与数值型字段类型不匹配")
    return text


def handle_missing_values_fill(df, column, method):
    """使用均值/中位数/众数或自定义值填充指定字段的缺失值，返回新的 DataFrame。"""
    _check_column(df, column)
    if method is None or str(method) == "":
        raise ValueError("填充方法不能为空")
    result = df.copy()
    series = result[column]
    if method == "mean":
        if not _is_numeric(series):
            raise ValueError("均值填充仅适用于数值型字段")
        value = series.mean()
    elif method == "median":
        if not _is_numeric(series):
            raise ValueError("中位数填充仅适用于数值型字段")
        value = series.median()
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段不存在可用的众数")
        value = modes.iloc[0]
    else:
        value = _parse_custom_fill(series, str(method))
    if pd.isna(value):
        raise ValueError("该字段无法计算有效的填充值")
    result[column] = series.fillna(value)
    return result


def missing_statistics(df):
    """返回按字段和按记录维度的缺失值统计。"""
    total_rows = len(df)
    total_cols = len(df.columns)
    missing_counts = [int(df[c].isna().sum()) for c in df.columns]
    fields = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": missing_counts,
    })
    if total_rows:
        fields["缺失比例"] = (fields["缺失数"] / total_rows).round(4)
    else:
        fields["缺失比例"] = 0.0

    per_record = df.isna().sum(axis=1)
    records = pd.DataFrame({
        "行号": per_record.index,
        "缺失字段数": per_record.values,
    })
    records = records[records["缺失字段数"] > 0].reset_index(drop=True)
    if total_cols:
        records["缺失比例"] = (records["缺失字段数"] / total_cols).round(4)
    return {
        "fields": fields,
        "records": records,
        "total_missing": int(df.isna().sum().sum()),
        "record_count_with_missing": int(len(records)),
    }


def delete_missing_values(df, column=None):
    """删除含缺失值的记录；指定字段时仅考虑该字段。"""
    if column is None:
        return df.dropna().reset_index(drop=True)
    _check_column(df, column)
    return df.dropna(subset=[column]).reset_index(drop=True)


def row_to_column(df, key_column, value_column, connector=", ", prefix="", suffix=""):
    """行转列：按聚合键分组，将值字段的各行内容加上前后缀后用连接符合并为一行。"""
    _check_column(df, key_column)
    _check_column(df, value_column)

    def _join(values):
        items = [f"{prefix}{v}{suffix}" for v in values if pd.notna(v)]
        return connector.join(items)

    result = df.groupby(key_column, sort=False)[value_column].agg(_join).reset_index()
    return result


def detect_delimiter(series):
    """自动识别字段中最常见的分隔符（逗号/分号/空格/Tab）。"""
    texts = [str(v) for v in series.dropna()]
    best, best_count = ",", 0
    for delimiter in CANDIDATE_DELIMITERS:
        count = sum(t.count(delimiter) for t in texts)
        if count > best_count:
            best, best_count = delimiter, count
    return best


def split_cell(value, delimiter):
    """按分隔符拆分单元格内容，去除空白项。"""
    if pd.isna(value):
        return []
    text = str(value)
    parts = text.split() if delimiter == " " else text.split(delimiter)
    return [p.strip() for p in parts if p.strip()]


def column_to_row(df, column, delimiter=None, text_mark="none", prefix="", suffix=""):
    """列转行：将字段按分隔符拆分，每个值单独成行，并可添加文本标记和前后缀。"""
    _check_column(df, column)
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
    if text_mark not in TEXT_MARK_MAP:
        raise ValueError("文本标记模式无效")
    mark = TEXT_MARK_MAP[text_mark]

    def _expand(value):
        return [f"{prefix}{mark}{p}{mark}{suffix}" for p in split_cell(value, delimiter)]

    result = df.copy()
    result[column] = result[column].map(_expand)
    result = result.explode(column)
    result = result[result[column].notna()].reset_index(drop=True)
    return result


def format_numeric(series, decimal_places=2, display_mode="decimal"):
    """数值格式化：小数位数、百分比或科学计数法。"""
    if display_mode not in NUMERIC_MODES:
        raise ValueError("数值显示模式无效")
    if not isinstance(decimal_places, int) or decimal_places < 0:
        raise ValueError("小数位数必须为非负整数")
    numeric = pd.to_numeric(series, errors="coerce")
    if display_mode == "decimal":
        return numeric.round(decimal_places)
    if display_mode == "percent":
        return numeric.map(
            lambda x: f"{x * 100:.{decimal_places}f}%" if pd.notna(x) else None)
    return numeric.map(
        lambda x: f"{x:.{decimal_places}e}" if pd.notna(x) else None)


def format_dates(series, date_format="ISO"):
    """日期标准化：ISO 8601 (YYYY-MM-DD) 或自定义 strftime 格式。"""
    pattern = "%Y-%m-%d" if str(date_format).upper() == "ISO" else str(date_format)
    try:
        _dt.datetime(2000, 1, 1).strftime(pattern)
    except ValueError:
        raise ValueError("日期格式无效")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    return parsed.dt.strftime(pattern)


def _remove_special(text):
    return re.sub(r"[^\w\s]", "", text)


_STRING_FUNCS = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "title": lambda s: s.title(),
    "trim": lambda s: s.strip(),
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "remove_special": _remove_special,
}


def process_strings(series, mode):
    """字符串处理：大小写转换、空格去除、特殊字符过滤。"""
    if mode not in _STRING_FUNCS:
        raise ValueError("字符串处理模式无效")
    func = _STRING_FUNCS[mode]
    return series.map(lambda v: func(str(v)) if pd.notna(v) else v)


def replace_enum_values(series, mapping):
    """枚举值替换：依据键值映射表替换字段中的取值。"""
    return series.map(lambda v: mapping.get(str(v), v) if pd.notna(v) else v)


def load_mapping_table(path):
    """读取映射表文件（CSV/Excel），前两列分别为原值和新值，返回字典。"""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        df = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        df = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 CSV 或 Excel 文件")
    if df.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）")
    mapping = {}
    for key, value in zip(df.iloc[:, 0], df.iloc[:, 1]):
        if pd.notna(key):
            mapping[str(key).strip()] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射项")
    return mapping


def _numeric_convertible(series):
    non_null = series.dropna()
    if non_null.empty:
        return False
    converted = pd.to_numeric(non_null, errors="coerce")
    return bool(converted.notna().all())


def apply_formatting_rules(df, rules):
    """依次应用格式化规则列表。每条规则为字典，包含 type 与 column 等键。

    type 取值: mapping(mapping), numeric(decimal_places, display_mode),
    date(date_format), string(mode)。
    对已转换为非数值文本的字段，数值规则会被跳过以避免重复格式化造成的数据丢失。
    """
    result = df.copy()
    for rule in rules:
        column = rule["column"]
        _check_column(result, column)
        rule_type = rule["type"]
        if rule_type == "mapping":
            result[column] = replace_enum_values(result[column], rule["mapping"])
        elif rule_type == "numeric":
            if not _numeric_convertible(result[column]):
                continue
            result[column] = format_numeric(
                result[column],
                rule.get("decimal_places", 2),
                rule.get("display_mode", "decimal"))
        elif rule_type == "date":
            result[column] = format_dates(result[column], rule.get("date_format", "ISO"))
        elif rule_type == "string":
            result[column] = process_strings(result[column], rule["mode"])
        else:
            raise ValueError("格式化规则类型无效")
    return result

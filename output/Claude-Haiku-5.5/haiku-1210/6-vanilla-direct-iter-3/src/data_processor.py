"""数据格式操作与数据内容清洗模块：行列转换、格式化、缺失值与异常值处理。"""
import os
import re
import warnings

import numpy as np
import pandas as pd

from analysis import is_numeric_column, iqr_bounds

DELIMITER_CANDIDATES = [",", ";", " ", "\t"]
DELIMITER_NAMES = {",": "逗号", ";": "分号", " ": "空格", "\t": "制表符"}
QUOTE_CHARS = {"none": "", "single": "'", "double": '"'}
STRING_MODES = ["upper", "lower", "title", "strip_all", "trim", "filter_special"]
STRING_MODE_NAMES = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "strip_all": "去除所有空格",
    "trim": "首尾去空格并合并中间空格",
    "filter_special": "过滤特殊字符",
}
NUMBER_MODES = ["fixed", "percent", "scientific"]
NUMBER_MODE_NAMES = {"fixed": "固定小数位", "percent": "百分比", "scientific": "科学计数法"}
DATE_FORMATS = {"iso": "%Y-%m-%d", "iso_datetime": "%Y-%m-%dT%H:%M:%S"}
DROP_METHODS = ("drop", "delete")


def _check_columns(df, *columns):
    for column in columns:
        if column not in df.columns:
            raise ValueError(f"字段不存在：{column}")


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def detect_delimiter(series):
    """自动识别字段中最常见的分隔符（逗号/分号/空格/Tab）。"""
    counts = {delimiter: 0 for delimiter in DELIMITER_CANDIDATES}
    for value in series.dropna().astype(str):
        for delimiter in DELIMITER_CANDIDATES:
            counts[delimiter] += value.count(delimiter)
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else ","


def split_values(value, delimiter):
    """按分隔符拆分单元格内容，去除空白项。"""
    text = str(value)
    if delimiter.strip() == "":
        parts = re.split(r"\s+", text.strip())
    else:
        parts = text.split(delimiter)
    return [part.strip() for part in parts if part.strip() != ""]


def row_to_column(df, key_column, value_column, connector=",", prefix="", suffix=""):
    """
    行转列（聚合）：按关键字段分组，将同组的值字段内容通过连接符合并为一个单元格。
    返回两列 DataFrame：关键字段、值字段。
    """
    _check_columns(df, key_column, value_column)
    if key_column == value_column:
        raise ValueError("聚合关键字段与值字段不能相同")
    work = df[[key_column, value_column]].dropna(subset=[value_column]).copy()
    work["_value_text"] = work[value_column].map(lambda item: f"{prefix}{item}{suffix}")
    result = (
        work.groupby(key_column, sort=False)["_value_text"]
        .agg(lambda series: connector.join(series))
        .reset_index()
        .rename(columns={"_value_text": value_column})
    )
    return result


def column_to_row(df, column, delimiter=None, quote="none", prefix="", suffix="", connector=None):
    """
    列转行：按分隔符拆分字段内容。
    connector 为 None 时逐行展开（每个值一行）；否则将处理后的值用连接符合并回同一单元格。
    quote 取值：none / single / double，决定每个值的文本标记。
    """
    _check_columns(df, column)
    if quote not in QUOTE_CHARS:
        raise ValueError("文本标记模式必须为 none、single 或 double")
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
    quote_char = QUOTE_CHARS[quote]

    def convert(items):
        return [f"{prefix}{quote_char}{item}{quote_char}{suffix}" for item in items]

    records = []
    for _, row in df.iterrows():
        raw = row[column]
        items = [] if pd.isna(raw) else split_values(raw, delimiter)
        converted = convert(items)
        if connector is None:
            if not converted:
                records.append(row.to_dict())
                continue
            for item in converted:
                new_row = row.to_dict()
                new_row[column] = item
                records.append(new_row)
        else:
            new_row = row.to_dict()
            new_row[column] = connector.join(converted) if converted else raw
            records.append(new_row)
    return pd.DataFrame(records, columns=list(df.columns))


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def replace_enum(df, column, mapping):
    """枚举值替换：根据映射表（原值 -> 新值）替换字段内容，未匹配的值保持不变。"""
    _check_columns(df, column)
    result = df.copy()
    lookup = {str(key).strip(): value for key, value in mapping.items()}

    def convert(value):
        if pd.isna(value):
            return value
        return lookup.get(str(value).strip(), value)

    result[column] = result[column].map(convert)
    return result


def load_mapping(path):
    """读取映射表文件（xlsx/xls/csv），第一列为原值，第二列为替换值。"""
    if not os.path.isfile(path):
        raise ValueError("映射文件不存在")
    extension = os.path.splitext(path)[1].lower()
    if extension in (".xlsx", ".xls"):
        frame = pd.read_excel(path)
    elif extension == ".csv":
        frame = pd.read_csv(path, encoding="utf-8-sig")
    else:
        raise ValueError("映射文件仅支持 .xlsx、.xls、.csv 格式")
    if frame.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、替换值")
    mapping = {}
    for key, value in zip(frame.iloc[:, 0], frame.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = value
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系")
    return mapping


def format_numeric(df, column, decimals=2, mode="fixed"):
    """数值格式化：fixed=固定小数位，percent=百分比字符串，scientific=科学计数法字符串。"""
    _check_columns(df, column)
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为非负整数")
    if mode not in NUMBER_MODES:
        raise ValueError("数值格式必须为 fixed、percent 或 scientific")
    if not is_numeric_column(df, column):
        raise ValueError(f"字段 {column} 不是数值型，无法进行数值格式化")
    result = df.copy()
    values = pd.to_numeric(result[column], errors="coerce")
    if mode == "fixed":
        result[column] = values.round(decimals)
    elif mode == "percent":
        result[column] = values.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%"
        )
    else:
        result[column] = values.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}e}"
        )
    return result


def standardize_dates(df, column, date_format="iso"):
    """日期标准化：支持 iso（YYYY-MM-DD）、iso_datetime 或自定义 strftime 格式。无法解析的值保持原样。"""
    _check_columns(df, column)
    fmt = DATE_FORMATS.get(date_format, date_format)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(df[column], errors="coerce")
        except (ValueError, TypeError, OverflowError):
            parsed = pd.Series(pd.NaT, index=df.index)
    ok = parsed.notna()
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(ok, df[column])
    return result


def process_strings(df, column, mode):
    """字符串处理：大小写转换、去空格、特殊字符过滤。"""
    _check_columns(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式不正确")
    result = df.copy()

    def convert(value):
        if pd.isna(value):
            return value
        text = str(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "strip_all":
            return re.sub(r"\s+", "", text)
        if mode == "trim":
            return re.sub(r"\s+", " ", text).strip()
        return re.sub(r"[^\w\s]", "", text)

    result[column] = result[column].map(convert)
    return result


def apply_format_rules(df, rules):
    """依次应用已配置的格式化规则，返回新的 DataFrame。"""
    result = df
    for rule in rules:
        column = rule.get("column")
        if column not in result.columns:
            continue
        operation = rule.get("op")
        if operation == "enum":
            result = replace_enum(result, column, rule["mapping"])
        elif operation == "number":
            result = format_numeric(result, column, rule["decimals"], rule["mode"])
        elif operation == "date":
            result = standardize_dates(result, column, rule["date_format"])
        elif operation == "string":
            result = process_strings(result, column, rule["mode"])
        else:
            raise ValueError(f"未知的格式化规则类型：{operation}")
    return result


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def missing_statistics(df):
    """缺失值统计：返回 (字段维度统计表, 记录维度统计表)。"""
    total = len(df)
    field_rows = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        ratio = round(missing / total * 100, 2) if total else 0.0
        field_rows.append({"字段名": str(column), "缺失数量": missing, "缺失比例(%)": ratio})
    field_df = pd.DataFrame(field_rows, columns=["字段名", "缺失数量", "缺失比例(%)"])

    row_missing = df.isna().sum(axis=1)
    counts = row_missing.value_counts().sort_index()
    record_df = pd.DataFrame({
        "缺失字段数": [int(index) for index in counts.index],
        "记录数": [int(value) for value in counts.values],
    }, columns=["缺失字段数", "记录数"])
    record_df["占比(%)"] = (record_df["记录数"] / total * 100).round(2) if total else 0.0
    return field_df, record_df


def _parse_custom_value(text, series):
    if text == "":
        raise ValueError("填充值不能为空")
    if is_numeric_column(pd.DataFrame({"_": series}), "_"):
        try:
            return float(text)
        except ValueError:
            raise ValueError(f"数值型字段的自定义填充值必须为数字：{text}")
    return text


def handle_missing_values_fill(df, column, method):
    """
    缺失值处理。method 取值：
    drop/delete（删除含缺失值的记录）、mean（均值）、median（中位数）、mode（众数），
    其他任意文本视为自定义填充值。返回处理后的 DataFrame。
    """
    _check_columns(df, column)
    result = df.copy()
    series = result[column]
    key = str(method).strip()
    lowered = key.lower()

    if lowered in DROP_METHODS:
        return result.dropna(subset=[column]).reset_index(drop=True)

    if lowered in ("mean", "median"):
        if not is_numeric_column(result, column):
            raise ValueError("均值与中位数填充仅适用于数值型字段")
        numeric = pd.to_numeric(series, errors="coerce")
        fill_value = numeric.mean() if lowered == "mean" else numeric.median()
    elif lowered == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用的众数（可能全部为缺失值）")
        fill_value = modes.iloc[0]
    else:
        fill_value = _parse_custom_value(key, series)

    if pd.isna(fill_value):
        raise ValueError("无法计算填充值（字段可能全部为缺失值）")
    if lowered in ("mean", "median", "mode") or is_numeric_column(result, column):
        if is_numeric_column(result, column):
            result[column] = pd.to_numeric(series, errors="coerce").fillna(fill_value)
            return result
    result[column] = series.fillna(fill_value)
    return result


# ---------------------------------------------------------------------------
# 异常值处理与 Z-score
# ---------------------------------------------------------------------------

def handle_outliers(df, column, action="mark"):
    """
    IQR 异常值处理。action: mark=新增异常标记列；replace=将异常值替换为非异常值的中位数。
    """
    _check_columns(df, column)
    if not is_numeric_column(df, column):
        raise ValueError("异常值处理仅适用于数值型字段")
    values = pd.to_numeric(df[column], errors="coerce")
    lower, upper = iqr_bounds(values)
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    result = df.copy()
    if action == "mark":
        result[f"{column}_异常标记"] = mask
        return result
    if action == "replace":
        normal = values[~mask]
        if normal.dropna().empty:
            raise ValueError("无法计算替换值（非异常值为空）")
        median = float(normal.median())
        result[column] = values.astype(float).where(~mask, median)
        return result
    raise ValueError("异常值处理方式必须为 mark 或 replace")


def zscore_transform(df, column, threshold=3.0):
    """Z-score 标准化：新增 Z 分数列与 Z 异常标记列（|Z| > 阈值）。"""
    _check_columns(df, column)
    if not is_numeric_column(df, column):
        raise ValueError("Z-score 转换仅适用于数值型字段")
    if threshold <= 0:
        raise ValueError("阈值必须大于 0")
    values = pd.to_numeric(df[column], errors="coerce").astype(float)
    mean = values.mean()
    std = values.std(ddof=0)
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为 0 或没有有效数据，无法计算 Z 分数")
    z_scores = (values - mean) / std
    result = df.copy()
    result[f"{column}_Z分数"] = z_scores.round(4)
    result[f"{column}_Z异常"] = (z_scores.abs() > threshold).fillna(False).astype(bool)
    return result


# ---------------------------------------------------------------------------
# 接口函数
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df, column, method):
    """对指定字段执行缺失值处理（删除/均值/中位数/众数/自定义值），返回处理后的 DataFrame。"""
    return _handle_missing(df, column, method)


def _handle_missing(df, column, method):
    return _handle_missing_impl(df, column, method)


_handle_missing_impl = handle_missing_values_fill.__wrapped__ if hasattr(handle_missing_values_fill, "__wrapped__") else None

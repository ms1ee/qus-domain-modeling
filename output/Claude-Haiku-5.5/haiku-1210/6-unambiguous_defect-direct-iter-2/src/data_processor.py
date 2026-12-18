"""数据处理：缺失值处理、异常值处理、行列转换、格式化与字符串处理。"""

import json
import os
import re
import warnings

import pandas as pd

from src.analysis import iqr_bounds

NUMERIC_TEXT = re.compile(r"^[+-]?\d+(\.\d+)?$")
CANDIDATE_DELIMITERS = {",": "逗号", ";": "分号", " ": "空格", "\t": "Tab"}
QUOTE_MODES = ("none", "double", "single", "nonnumeric")
FORMAT_MODES = ("fixed", "percent", "scientific")
DATE_FORMATS = {
    "iso": "%Y-%m-%d",
    "iso_datetime": "%Y-%m-%dT%H:%M:%S",
}
STRING_MODES = {
    "upper": lambda text: text.upper(),
    "lower": lambda text: text.lower(),
    "title": lambda text: text.title(),
    "strip": lambda text: text.strip(),
    "remove_spaces": lambda text: re.sub(r"\s+", "", text),
    "filter_special": lambda text: re.sub(r"[^\w\s]", "", text),
}


def _ensure_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _ensure_numeric(df, column):
    _ensure_column(df, column)
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError(f"字段 {column} 不是数值型，无法执行该操作。")


# ---------------------------------------------------------------- 缺失值处理

def missing_statistics(df):
    """缺失值统计：按字段与按记录两个维度。"""
    total = len(df)
    missing_counts = df.isna().sum()
    field_stats = pd.DataFrame({
        "字段名": list(df.columns),
        "缺失数量": [int(missing_counts[c]) for c in df.columns],
        "缺失比例": [round(missing_counts[c] / total, 4) if total else 0.0 for c in df.columns],
    })
    row_missing = df.isna().sum(axis=1)
    distribution = (
        row_missing.value_counts().sort_index()
        .rename_axis("缺失字段数").reset_index(name="记录数")
    )
    return {
        "field_stats": field_stats,
        "rows_with_missing": int((row_missing > 0).sum()),
        "row_distribution": distribution,
    }


def drop_missing_rows(df, how="any"):
    """删除含缺失值的记录。how: any（任一缺失即删除）/ all（全部缺失才删除）。"""
    if how not in ("any", "all"):
        raise ValueError("删除规则必须为 any 或 all。")
    return df.dropna(how=how).reset_index(drop=True)


def drop_missing_columns(df, ratio):
    """删除缺失比例超过阈值的字段。"""
    if not 0 <= ratio <= 1:
        raise ValueError("缺失比例阈值必须在 0 到 1 之间。")
    if len(df) == 0:
        return df.copy()
    missing_ratio = df.isna().mean()
    to_drop = missing_ratio[missing_ratio > ratio].index.tolist()
    return df.drop(columns=to_drop)


def handle_missing_values_fill(df, column, method):
    """使用指定方法填充字段缺失值，返回填充后的 DataFrame（副本）。

    method: mean / median / mode / zero / ffill / bfill
    """
    _ensure_column(df, column)
    valid_methods = ("mean", "median", "mode", "zero", "ffill", "bfill")
    if method not in valid_methods:
        raise ValueError(f"不支持的填充方法：{method}")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median", "zero"):
        _ensure_numeric(result, column)
    if method == "mean":
        fill_value = series.mean()
    elif method == "median":
        fill_value = series.median()
    elif method == "zero":
        fill_value = 0
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError(f"字段 {column} 没有可用的众数。")
        fill_value = modes.iloc[0]
    else:
        fill_value = None

    if method in ("ffill", "bfill"):
        result[column] = series.ffill() if method == "ffill" else series.bfill()
        return result
    if pd.isna(fill_value):
        raise ValueError(f"字段 {column} 无法计算填充值（可能全部为缺失）。")
    result[column] = series.fillna(fill_value)
    return result


def fill_missing_constant(df, column, value):
    """使用用户指定的常量填充缺失值。数值字段会尝试转换为数值。"""
    _ensure_column(df, column)
    result = df.copy()
    if pd.api.types.is_numeric_dtype(result[column]):
        try:
            value = float(value)
        except ValueError as exc:
            raise ValueError("数值字段的填充值必须为数字。") from exc
    result[column] = result[column].fillna(value)
    return result


# ---------------------------------------------------------------- 异常值处理

def handle_outliers(df, column, method):
    """基于 IQR 的异常值处理。

    method: mark（新增异常标记列）/ remove（删除异常记录）/
            median（用中位数替换）/ clip（截断至上下界）
    """
    _ensure_numeric(df, column)
    valid_methods = ("mark", "remove", "median", "clip")
    if method not in valid_methods:
        raise ValueError(f"不支持的异常值处理方式：{method}")
    values = pd.to_numeric(df[column], errors="coerce")
    _, _, low, high = iqr_bounds(values)
    outlier = values.notna() & ((values < low) | (values > high))
    result = df.copy()
    if method == "mark":
        result[f"{column}_异常标记"] = outlier
    elif method == "remove":
        result = df[~outlier].reset_index(drop=True)
    elif method == "median":
        normal_median = values[~outlier].median()
        result[column] = values.where(~outlier, normal_median)
    else:
        result[column] = values.clip(lower=low, upper=high)
    return result


# ---------------------------------------------------------------- 行列转换

def detect_delimiter(series):
    """自动识别分隔符（逗号/分号/空格/Tab），按出现次数最多者判定；无分隔符返回 None。"""
    samples = [str(value) for value in series.dropna().head(200)]
    best, best_score = None, 0
    for delimiter in CANDIDATE_DELIMITERS:
        score = sum(text.count(delimiter) for text in samples)
        if score > best_score:
            best, best_score = delimiter, score
    return best


def split_value(value, delimiter):
    if value is None or pd.isna(value):
        return []
    text = str(value)
    if delimiter is None:
        pieces = [text]
    elif delimiter == " ":
        pieces = text.split()
    else:
        pieces = text.split(delimiter)
    return [piece.strip() for piece in pieces if piece.strip() != ""]


def quote_value(text, quote_mode):
    """文本标记：none 不加引号 / double 双引号 / single 单引号 / nonnumeric 仅非数值加双引号。"""
    if quote_mode == "none":
        return text
    if quote_mode == "double":
        return '"' + text.replace('"', '""') + '"'
    if quote_mode == "single":
        return "'" + text.replace("'", "''") + "'"
    if quote_mode == "nonnumeric":
        if NUMERIC_TEXT.match(text.strip()):
            return text
        return '"' + text.replace('"', '""') + '"'
    raise ValueError(f"不支持的引号模式：{quote_mode}")


def row_to_column(df, key_columns, value_column, mode="spread", connector=";",
                  prefix="", suffix=""):
    """行转列：按关键字段聚合，将值字段的多行值转换为列或合并到单个单元格。

    mode: spread 展开为 值字段_1、值字段_2 …；join 使用 connector 合并到单个单元格。
    prefix / suffix 会添加到每个值的前后。
    """
    keys = list(key_columns)
    if not keys:
        raise ValueError("请至少指定一个聚合关键字段。")
    for column in keys + [value_column]:
        _ensure_column(df, column)
    if value_column in keys:
        raise ValueError("值字段不能与关键字段相同。")
    if mode not in ("spread", "join"):
        raise ValueError("转换方式必须为 spread 或 join。")

    key_frame = df[keys].astype(object).where(df[keys].notna(), None)
    buckets = {}
    for key, value in zip(key_frame.itertuples(index=False, name=None), df[value_column]):
        values = buckets.setdefault(key, [])
        if pd.isna(value):
            continue
        values.append(f"{prefix}{value}{suffix}")

    records = []
    for key, values in buckets.items():
        record = dict(zip(keys, key))
        if mode == "join":
            record[value_column] = connector.join(values)
        else:
            for index, item in enumerate(values, 1):
                record[f"{value_column}_{index}"] = item
        records.append(record)
    if not records:
        return pd.DataFrame(columns=keys + [value_column])
    return pd.DataFrame(records)


def column_to_row(df, column, delimiter="auto", quote_mode="none", prefix="",
                  suffix="", output_mode="rows", connector=" "):
    """列转行：将字段中以分隔符连接的多个值拆分为多行（rows），
    或将拆分后的值以 connector 合并回单个单元格（join）。

    delimiter: auto / ',' / ';' / ' ' / '\\t'
    """
    _ensure_column(df, column)
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的引号模式：{quote_mode}")
    if output_mode not in ("rows", "join"):
        raise ValueError("输出方式必须为 rows 或 join。")
    if delimiter == "auto":
        resolved = detect_delimiter(df[column])
    elif delimiter in CANDIDATE_DELIMITERS:
        resolved = delimiter
    else:
        raise ValueError("不支持的分隔符。")

    def decorate(piece):
        return quote_value(f"{prefix}{piece}{suffix}", quote_mode)

    pieces = df[column].map(lambda value: [decorate(p) for p in split_value(value, resolved)])
    result = df.copy()
    if output_mode == "rows":
        result[column] = pieces
        result = result.explode(column, ignore_index=True)
    else:
        result[column] = pieces.map(lambda items: connector.join(items) if items else None)
    return result


# ---------------------------------------------------------------- 数据格式化

def load_mapping_file(path):
    """读取枚举映射表：前两列分别为原始值与目标值（csv/xlsx/xls），或 json 对象。"""
    extension = os.path.splitext(path)[1].lower()
    if extension == ".json":
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("JSON 映射文件必须为对象（键值对）。")
        mapping = {str(k).strip(): str(v).strip() for k, v in data.items()}
    elif extension == ".csv":
        try:
            table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        except UnicodeDecodeError:
            table = pd.read_csv(path, dtype=str, encoding="gbk")
        mapping = _mapping_from_table(table)
    elif extension in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
        mapping = _mapping_from_table(table)
    else:
        raise ValueError("映射文件仅支持 .csv/.xlsx/.xls/.json 格式。")
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系。")
    return mapping


def _mapping_from_table(table):
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原始值、目标值。")
    table = table.iloc[:, :2].dropna(subset=[table.columns[0]])
    mapping = {}
    for source, target in zip(table.iloc[:, 0], table.iloc[:, 1]):
        key = str(source).strip()
        mapping[key] = "" if pd.isna(target) else str(target).strip()
    return mapping


def replace_enum(df, column, mapping):
    """枚举值替换：未在映射表中的值保持不变。"""
    _ensure_column(df, column)
    result = df.copy()

    def _map(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value), value)

    result[column] = result[column].map(_map)
    return result


def format_numeric(df, column, decimals=2, mode="fixed"):
    """数值格式化：fixed 保留小数；percent 百分比字符串；scientific 科学计数法字符串。"""
    _ensure_column(df, column)
    if mode not in FORMAT_MODES:
        raise ValueError(f"不支持的数值格式：{mode}")
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为非负整数。")
    numbers = pd.to_numeric(df[column], errors="coerce")
    if (df[column].notna() & numbers.isna()).any():
        raise ValueError(f"字段 {column} 包含无法转换为数值的内容。")
    result = df.copy()
    if mode == "fixed":
        result[column] = numbers.round(decimals)
    elif mode == "percent":
        result[column] = numbers.map(
            lambda x: f"{x * 100:.{decimals}f}%" if pd.notna(x) else None)
    else:
        result[column] = numbers.map(
            lambda x: f"{x:.{decimals}e}" if pd.notna(x) else None)
    return result


def format_dates(df, column, fmt=DATE_FORMATS["iso"]):
    """日期标准化：统一输出为指定格式（默认 ISO 8601 日期），无法解析的保留原值。"""
    _ensure_column(df, column)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    result = df.copy()
    formatted = parsed.dt.strftime(fmt)
    result[column] = formatted.where(parsed.notna(), df[column])
    return result


def string_process(df, column, mode):
    """字符串处理：upper/lower/title/strip/remove_spaces/filter_special。"""
    _ensure_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理模式：{mode}")
    func = STRING_MODES[mode]
    result = df.copy()
    result[column] = result[column].map(
        lambda value: func(str(value)) if pd.notna(value) else value)
    return result


def describe_rule(rule):
    kind = rule.get("type")
    column = rule.get("column")
    if kind == "enum":
        return f"[枚举替换] 字段={column}，映射条目数={len(rule.get('mapping', {}))}"
    if kind == "numeric":
        return f"[数值格式] 字段={column}，方式={rule.get('mode')}，小数位={rule.get('decimals')}"
    if kind == "date":
        return f"[日期标准化] 字段={column}，格式={rule.get('fmt')}"
    if kind == "string":
        return f"[字符串处理] 字段={column}，模式={rule.get('mode')}"
    return f"[未知规则] {rule}"


def apply_format_rules(df, rules):
    """依次应用已配置的格式化规则，返回新 DataFrame。"""
    result = df.copy()
    for rule in rules:
        column = rule.get("column")
        if column not in result.columns:
            continue
        kind = rule.get("type")
        if kind == "enum":
            result = replace_enum(result, column, rule["mapping"])
        elif kind == "numeric":
            result = format_numeric(result, column, rule.get("decimals", 2),
                                    rule.get("mode", "fixed"))
        elif kind == "date":
            result = format_dates(result, column, rule.get("fmt", DATE_FORMATS["iso"]))
        elif kind == "string":
            result = string_process(result, column, rule["mode"])
    return result

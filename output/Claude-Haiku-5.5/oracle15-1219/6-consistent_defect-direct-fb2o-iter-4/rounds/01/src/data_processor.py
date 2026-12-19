"""数据格式操作、缺失值处理、异常值处理与格式化规则应用。"""
import re
import warnings

import pandas as pd

from analysis import iqr_bounds, is_numeric_column

FILL_METHODS = ("mean", "median", "mode")
NUMERIC_MODES = ("decimal", "percent", "scientific")
DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
STRING_MODES = ("upper", "lower", "title", "remove_spaces", "filter_special")
OUTLIER_ACTIONS = ("mark", "replace_median", "replace_bounds")
TEXT_MARKS = ("none", "single", "double")
OUTLIER_FLAG_SUFFIX = "_异常标记"
ZSCORE_SUFFIX = "_zscore"
ZSCORE_FLAG_SUFFIX = "_zscore异常"

_SPECIAL_CHARS = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff]")
_SPACES = re.compile(r"\s+")


# ---------------------------------------------------------------- 内部工具
def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _check_numeric(df, column):
    _check_column(df, column)
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段 “{column}” 不是数值型字段，该操作仅适用于数值型字段。")


def _to_numeric(series):
    return pd.to_numeric(series, errors="coerce")


def _to_datetime(series):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.to_datetime(series, errors="coerce")


def _as_text(value):
    """将单元格值转换为文本；整数型浮点数去掉小数部分。"""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _most_frequent(series):
    """返回出现次数最多的非缺失值；次数相同时取在数据中最先出现的值。"""
    counts = {}
    for value in series.dropna():
        key = value.item() if hasattr(value, "item") else value
        counts[key] = counts.get(key, 0) + 1
    if not counts:
        raise ValueError("该字段没有可用的众数。")
    best_key = None
    best_count = -1
    for key, count in counts.items():
        if count > best_count:
            best_key, best_count = key, count
    return best_key


# ---------------------------------------------------------------- 缺失值处理
def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """对字段的缺失值进行填充，返回填充后的新 DataFrame。

    Args:
        df: 待处理的数据。
        column: 字段名。众数填充适用于任意类型字段；均值、中位数和自定义值仅适用于数值型字段。
        method: "mean"（均值）、"median"（中位数）、"mode"（众数），
            或 "custom:<数值>"（自定义填充值）。

    Raises:
        ValueError: 字段不存在、填充方式无效、字段类型不适用或无法计算填充值。
    """
    _check_column(df, column)
    result = df.copy()
    method_text = str(method).strip()
    lowered = method_text.lower()

    if lowered == "mode":
        value = _most_frequent(result[column])
        result[column] = result[column].fillna(value)
        return result

    _check_numeric(df, column)
    series = _to_numeric(result[column])

    if lowered == "mean":
        value = series.mean()
    elif lowered == "median":
        value = series.median()
    elif lowered.startswith("custom:"):
        raw_value = method_text[len("custom:"):].strip()
        try:
            value = float(raw_value)
        except ValueError as exc:
            raise ValueError("自定义填充值必须为数值。") from exc
    else:
        raise ValueError(f"不支持的填充方式：{method}")

    if pd.isna(value):
        raise ValueError("无法计算填充值（字段可能全部为缺失）。")
    result[column] = series.fillna(value)
    return result


def delete_missing_rows(df, columns=None) -> pd.DataFrame:
    """删除含缺失值的记录。columns 为空时检查所有字段。"""
    if columns:
        for column in columns:
            _check_column(df, column)
    return df.dropna(subset=columns or None).reset_index(drop=True)


def missing_record_stats(df) -> dict:
    """按记录维度统计缺失情况。"""
    total = len(df)
    has_missing = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "total_records": total,
        "records_with_missing": has_missing,
        "complete_records": total - has_missing,
        "missing_ratio": (has_missing / total) if total else 0.0,
    }


# ---------------------------------------------------------------- 异常值处理
def handle_outliers(df, column, action) -> pd.DataFrame:
    """基于 IQR 判定异常值并进行标记或替换。

    action:
        "mark": 新增布尔列 “<字段>_异常标记”。
        "replace_median": 异常值替换为该字段中位数。
        "replace_bounds": 异常值截断为 IQR 上下界。
    """
    _check_numeric(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError("不支持的异常值处理方式。")
    values = _to_numeric(df[column])
    lower, upper = iqr_bounds(values)
    if pd.isna(lower) or pd.isna(upper):
        raise ValueError("字段没有有效数值，无法检测异常值。")
    mask = (values < lower) | (values > upper)
    result = df.copy()
    if action == "mark":
        result[column + OUTLIER_FLAG_SUFFIX] = mask.astype(bool)
    elif action == "replace_median":
        result[column] = values.mask(mask, values.median())
    else:
        result[column] = values.clip(lower=lower, upper=upper)
    return result


def zscore_normalize(df, column, threshold) -> pd.DataFrame:
    """Z-score 标准化。新增 “<字段>_zscore” 列，并依据阈值标记 |z| > threshold 的记录。"""
    _check_numeric(df, column)
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score 阈值必须为大于 0 的数值。")
    values = _to_numeric(df[column])
    mean = values.mean()
    std = values.std()
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为 0 或数据不足，无法进行 Z-score 标准化。")
    z_values = (values - mean) / std
    result = df.copy()
    result[column + ZSCORE_SUFFIX] = z_values
    result[column + ZSCORE_FLAG_SUFFIX] = z_values.abs() > threshold
    return result


# ---------------------------------------------------------------- 格式化
def map_enumerated_values(df, column, mapping: dict) -> pd.DataFrame:
    """按映射字典替换枚举值（键为原值文本，值为新值）。"""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射规则为空。")
    result = df.copy()
    result[column] = df[column].map(
        lambda v: v if pd.isna(v) else mapping.get(_as_text(v), v)
    )
    return result


def parse_mapping_pairs(lines) -> dict:
    """将 key=value 形式的文本行解析为映射字典。空行被忽略。"""
    mapping = {}
    for line in lines:
        text = line.strip()
        if not text:
            continue
        if "=" not in text:
            raise ValueError(f"格式错误：“{text}”，请使用 key=value 格式。")
        key, value = text.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError("映射的原值不能为空。")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("未输入任何有效映射。")
    return mapping


def format_numeric(df, column, decimals, mode) -> pd.DataFrame:
    """数值格式化。

    mode: "decimal" 保留小数位（数值型）；"percent" 转为百分比文本；
    "scientific" 转为科学计数法文本。
    """
    _check_numeric(df, column)
    if mode not in NUMERIC_MODES:
        raise ValueError("数值格式化方式无效。")
    if not isinstance(decimals, int) or isinstance(decimals, bool) or not 0 <= decimals <= 15:
        raise ValueError("小数位数必须为 0 到 15 之间的整数。")
    values = _to_numeric(df[column])
    result = df.copy()
    if mode == "decimal":
        result[column] = values.round(decimals)
    elif mode == "percent":
        result[column] = values.map(
            lambda v: None if pd.isna(v) else f"{v * 100:.{decimals}f}%"
        )
    else:
        result[column] = values.map(
            lambda v: None if pd.isna(v) else f"{v:.{decimals}e}"
        )
    return result


def standardize_dates(df, column, fmt="date") -> pd.DataFrame:
    """日期标准化为 ISO 8601 格式。fmt: "date" 为 YYYY-MM-DD，"datetime" 为 YYYY-MM-DDTHH:MM:SS。"""
    _check_column(df, column)
    if fmt not in DATE_FORMATS:
        raise ValueError("日期格式选项无效。")
    parsed = _to_datetime(df[column])
    result = df.copy()
    result[column] = parsed.dt.strftime(DATE_FORMATS[fmt])
    return result


def _apply_string_mode(text, mode):
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "remove_spaces":
        return _SPACES.sub("", text)
    return _SPECIAL_CHARS.sub("", text)


def process_strings(df, column, mode) -> pd.DataFrame:
    """字符串处理：大小写转换、去除空格、过滤特殊字符（保留字母、数字、中文）。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式无效。")
    result = df.copy()
    result[column] = df[column].map(
        lambda v: v if pd.isna(v) else _apply_string_mode(str(v), mode)
    )
    return result


# ---------------------------------------------------------------- 行列转换
def _wrap_mark(text, mark):
    if mark == "single":
        return f"'{text}'"
    if mark == "double":
        return f'"{text}"'
    return text


def transform_row_to_column(df, key_column, value_column, delimiter=",",
                            connector="", prefix="", suffix="") -> pd.DataFrame:
    """行转列：按聚合键分组，将同一键下的取值合并为一个字符串。

    每个取值加上 prefix / suffix；取值之间使用 delimiter + connector 连接。
    返回列为 [key_column, value_column] 的 DataFrame。
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    joiner = delimiter + connector
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        items = [prefix + _as_text(v) + suffix for v in group[value_column] if not pd.isna(v)]
        rows.append({key_column: key, value_column: joiner.join(items)})
    return pd.DataFrame(rows, columns=[key_column, value_column])


def transform_column_to_row(df, value_column, key_column=None, text_mark="none",
                            connector="", prefix="", suffix="") -> pd.DataFrame:
    """列转行（按行模式）：将列中取值以逗号连接为一行文本。

    text_mark: "none" 不加标记；"single" 单引号；"double" 双引号。
    key_column 为空时整列生成一行；否则按键分组，每组生成一行。
    """
    _check_column(df, value_column)
    if key_column is not None:
        _check_column(df, key_column)
    if text_mark not in TEXT_MARKS:
        raise ValueError("文本标记方式无效。")
    joiner = "," + connector

    def build(values):
        items = [_wrap_mark(prefix + _as_text(v) + suffix, text_mark)
                 for v in values if not pd.isna(v)]
        return joiner.join(items)

    if key_column is None:
        return pd.DataFrame({value_column: [build(df[value_column])]})
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        rows.append({key_column: key, value_column: build(group[value_column])})
    return pd.DataFrame(rows, columns=[key_column, value_column])


# ---------------------------------------------------------------- 导出规则
def apply_format_rules(df, rules):
    """依次应用已配置的格式化规则。

    rules 结构：
        {"mapping": {字段: {原值: 新值}},
         "string": {字段: 模式},
         "date": {字段: 日期格式},
         "numeric": {字段: {"decimals": int, "mode": str}}}
    """
    if not rules:
        return df
    result = df.copy()
    for column, mapping in rules.get("mapping", {}).items():
        if column in result.columns:
            result = map_enumerated_values(result, column, mapping)
    for column, mode in rules.get("string", {}).items():
        if column in result.columns:
            result = process_strings(result, column, mode)
    for column, fmt in rules.get("date", {}).items():
        if column in result.columns:
            result = standardize_dates(result, column, fmt)
    for column, cfg in rules.get("numeric", {}).items():
        if column in result.columns and is_numeric_column(result[column]):
            result = format_numeric(result, column, cfg["decimals"], cfg["mode"])
    return result

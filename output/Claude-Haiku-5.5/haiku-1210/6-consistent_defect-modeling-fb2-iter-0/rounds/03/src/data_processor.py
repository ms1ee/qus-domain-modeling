"""数据预处理模块：缺失值处理、异常值处理、行列转换与格式化。"""
import re
import warnings
from collections import Counter

import pandas as pd

from analysis import is_numeric_field, iqr_bounds, zscore_normalize, zscore_params

OUTLIER_FLAG_SUFFIX = "_异常标记"
ZSCORE_SUFFIX = "_Z分数"
FILL_METHODS = ("mean", "median", "mode")
FILL_METHOD_ALIASES = {
    "mean": "mean",
    "average": "mean",
    "avg": "mean",
    "均值": "mean",
    "median": "median",
    "中位数": "median",
    "mode": "mode",
    "most_frequent": "mode",
    "most frequent": "mode",
    "most-frequent": "mode",
    "frequent": "mode",
    "众数": "mode",
}
TEXT_MARK_SYMBOLS = {"single": "'", "double": '"', "none": ""}
DATE_TARGET_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
CASE_MODES = ("none", "upper", "lower", "title")
_SPECIAL_CHARS = re.compile(r"[^\w\u4e00-\u9fff]")
_WHITESPACE = re.compile(r"\s+")


def _require_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _require_numeric(df, column):
    _require_column(df, column)
    if not is_numeric_field(df[column]):
        raise ValueError(f"字段“{column}”不是数值字段。")


def _key_of(value):
    """将单元格值规范化为映射查找用的字符串键（整数型浮点数去掉 .0）。"""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df, column, method):
    """填充缺失值，返回填充后的 DataFrame（原 DataFrame 不被修改）。

    method:
      "mean"（均值）、"median"（中位数）：仅适用于数值字段；
      "mode"（众数，别名 most_frequent 等）：适用于任意字段，出现次数相同时取最先出现的值；
      其他可转换为数值的字符串：作为自定义填充值，仅适用于数值字段。
    """
    _require_column(df, column)
    result = df.copy()
    method_text = str(method).strip().lower()
    canonical = FILL_METHOD_ALIASES.get(method_text)

    if canonical == "mode":
        raw = result[column]
        valid = raw.dropna().tolist()
        if not valid:
            raise ValueError("无法计算众数：该字段没有有效数据。")
        counter = Counter(valid)
        value = max(counter, key=lambda item: counter[item])
        result[column] = raw.fillna(value)
        return result

    _require_numeric(df, column)
    series = pd.to_numeric(result[column], errors="coerce")

    if canonical == "mean":
        value = series.mean()
    elif canonical == "median":
        value = series.median()
    else:
        try:
            value = float(str(method).strip())
        except ValueError:
            raise ValueError(f"填充方法无效：{method}（应为 mean、median、mode 或数值）。")
        if pd.isna(value) or value in (float("inf"), float("-inf")):
            raise ValueError("自定义填充值必须是有限数值。")

    if pd.isna(value):
        raise ValueError("该字段没有可用于计算填充值的有效数据。")
    result[column] = series.fillna(value)
    return result


def delete_missing_rows(df, columns=None):
    """删除含缺失值的记录；columns 为空时检查全部字段。"""
    if columns:
        for column in columns:
            _require_column(df, column)
        return df.dropna(subset=list(columns)).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


# ---------------------------------------------------------------------------
# 异常值处理
# ---------------------------------------------------------------------------

def handle_outliers(df, column, method, action, threshold=None):
    """异常值处理。

    method: "iqr" 或 "zscore"；action: "mark"（新增异常标记列）或 "replace"（截断至边界）。
    """
    _require_numeric(df, column)
    values = pd.to_numeric(df[column], errors="coerce")
    if method == "iqr":
        lower, upper = iqr_bounds(values)
    elif method == "zscore":
        if threshold is None or threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0。")
        mean, std = zscore_params(values)
        lower = mean - threshold * std
        upper = mean + threshold * std
    else:
        raise ValueError("异常检测方法无效，应为 iqr 或 zscore。")

    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    result = df.copy()
    if action == "mark":
        result[column + OUTLIER_FLAG_SUFFIX] = mask
    elif action == "replace":
        result[column] = values.clip(lower=lower, upper=upper)
    else:
        raise ValueError("异常值处理方式无效，应为 mark 或 replace。")
    return result


def zscore_transform(df, column):
    """Z-score 标准化转换：新增 <字段>_Z分数 列，原字段保持不变。"""
    _require_numeric(df, column)
    result = df.copy()
    result[column + ZSCORE_SUFFIX] = zscore_normalize(df, column)
    return result


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def row_to_column(df, key_columns, value_column, delimiter=",", connector="", prefix="", suffix=""):
    """行转列（聚合）：按聚合键分组，将值字段的各值加前后缀后用分隔符合并为一个单元格。

    分隔符之后可附加中间连接符，即各项之间的实际分隔为 delimiter + connector。
    """
    if not key_columns:
        raise ValueError("请至少选择一个聚合键字段。")
    for column in key_columns:
        _require_column(df, column)
    _require_column(df, value_column)
    if value_column in key_columns:
        raise ValueError("值字段不能同时作为聚合键字段。")

    separator = delimiter + connector

    def join_values(series):
        items = [f"{prefix}{value}{suffix}" for value in series.dropna().tolist()]
        return separator.join(items)

    grouped = df.groupby(list(key_columns), sort=False, dropna=False)[value_column].apply(join_values)
    return grouped.reset_index()


def column_to_row(df, columns, text_mark="none", connector="", prefix="", suffix=""):
    """列转行（逐行模式）：每条记录所选字段的值按逗号合并为一个文本。

    text_mark: "single"（单引号）、"double"（双引号）、"none"（不加标记）。
    返回 DataFrame，列为 行号、合并文本。
    """
    if not columns:
        raise ValueError("请至少选择一个需要合并的字段。")
    for column in columns:
        _require_column(df, column)
    if text_mark not in TEXT_MARK_SYMBOLS:
        raise ValueError("文本标记方式无效。")
    mark = TEXT_MARK_SYMBOLS[text_mark]
    separator = "," + connector

    texts = []
    for _, row in df[list(columns)].iterrows():
        items = [
            f"{mark}{prefix}{row[column]}{suffix}{mark}"
            for column in columns
            if not pd.isna(row[column])
        ]
        texts.append(separator.join(items))
    return pd.DataFrame({"行号": range(1, len(df) + 1), "合并文本": texts})


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def replace_enum_values(df, column, mapping):
    """枚举值替换：mapping 为 {原值: 新值}，按字符串匹配替换。"""
    _require_column(df, column)
    if not mapping:
        raise ValueError("枚举映射不能为空。")
    normalized = {str(key).strip(): value for key, value in mapping.items()}
    result = df.copy()

    def replace(value):
        if pd.isna(value):
            return value
        return normalized.get(_key_of(value), value)

    result[column] = result[column].map(replace)
    return result


def format_numeric(df, column, decimal_places=2, as_percentage=False, scientific=False):
    """数值格式化：小数位数、百分比显示、科学计数法。"""
    _require_numeric(df, column)
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数。")
    result = df.copy()
    values = pd.to_numeric(result[column], errors="coerce")
    if as_percentage:
        values = values * 100

    if scientific:
        def render(value):
            return f"{value:.{decimal_places}e}"
    else:
        def render(value):
            return f"{value:.{decimal_places}f}"

    if scientific or as_percentage:
        def cell(value):
            if pd.isna(value):
                return value
            text = render(value)
            return text + "%" if as_percentage else text

        result[column] = values.map(cell)
    else:
        result[column] = values.round(decimal_places)
    return result


def standardize_dates(df, column, target_format="date"):
    """日期标准化为 ISO 8601：date -> YYYY-MM-DD，datetime -> YYYY-MM-DDTHH:MM:SS。

    无法解析的原始值保持不变。
    """
    _require_column(df, column)
    if target_format not in DATE_TARGET_FORMATS:
        raise ValueError("目标日期格式无效，应为 date 或 datetime。")
    original = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    formatted = parsed.dt.strftime(DATE_TARGET_FORMATS[target_format])
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), original)
    return result


def process_strings(df, column, case_conversion="none", remove_spaces=False, filter_special=False):
    """字符串处理：去除空白、过滤特殊字符（保留字母、数字、下划线、中文），以及大小写转换。"""
    _require_column(df, column)
    if case_conversion not in CASE_MODES:
        raise ValueError("大小写转换方式无效。")

    def transform(value):
        if pd.isna(value):
            return value
        text = str(value)
        if remove_spaces:
            text = _WHITESPACE.sub("", text)
        if filter_special:
            text = _SPECIAL_CHARS.sub("", text)
        if case_conversion == "upper":
            text = text.upper()
        elif case_conversion == "lower":
            text = text.lower()
        elif case_conversion == "title":
            text = text.title()
        return text

    result = df.copy()
    result[column] = result[column].map(transform)
    return result


def apply_formatting_rules(df, rules):
    """按顺序应用已配置的格式化规则。规则字段不存在于当前数据时跳过。

    规则格式：
      {"type": "enum", "column": c, "mapping": {...}}
      {"type": "numeric", "column": c, "decimal_places": n, "as_percentage": b, "scientific": b}
      {"type": "date", "column": c, "target_format": "date"|"datetime"}
      {"type": "string", "column": c, "case_conversion": m, "remove_spaces": b, "filter_special": b}
    """
    result = df
    for rule in rules:
        column = rule.get("column")
        if column not in result.columns:
            continue
        kind = rule.get("type")
        if kind == "enum":
            result = replace_enum_values(result, column, rule["mapping"])
        elif kind == "numeric":
            result = format_numeric(
                result,
                column,
                decimal_places=rule.get("decimal_places", 2),
                as_percentage=rule.get("as_percentage", False),
                scientific=rule.get("scientific", False),
            )
        elif kind == "date":
            result = standardize_dates(result, column, rule.get("target_format", "date"))
        elif kind == "string":
            result = process_strings(
                result,
                column,
                case_conversion=rule.get("case_conversion", "none"),
                remove_spaces=rule.get("remove_spaces", False),
                filter_special=rule.get("filter_special", False),
            )
        else:
            raise ValueError(f"未知的格式化规则类型：{kind}")
    return result

"""数据格式操作与数据内容清洗模块。"""

import re

import pandas as pd

TEXT_MARK_MODES = ("none", "single", "double")
NUMBER_FORMAT_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")
FILL_METHODS = ("mean", "median", "mode", "custom")
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_STRATEGIES = ("median", "mean", "clip")
CATEGORY_MAX_DISTINCT = 10
ISO_DATE_FORMAT = "%Y-%m-%d"
_DATE_PATTERN = r"^\s*\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
_SPECIAL_CHARS_PATTERN = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff\s]")
_SPACES_PATTERN = re.compile(r"\s+")


# ---------------------------------------------------------------------------
# 字段校验与类型识别
# ---------------------------------------------------------------------------

def require_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def is_numeric_series(series):
    """判断是否为数值型（布尔型不计入）。"""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def require_numeric_column(df, column):
    require_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段，无法执行该操作。")


def field_data_type(series):
    """返回字段数据类型：numerical（数值型）、date（日期型）或 text（文本型）。"""
    if pd.api.types.is_bool_dtype(series):
        return "text"
    if is_numeric_series(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    values = series.dropna()
    if values.empty:
        return "text"
    sample = values.astype(str)
    ratio = sample.str.match(_DATE_PATTERN).mean()
    return "date" if ratio >= 0.9 else "text"


def is_numerical_stat_field(series):
    """数值字段（唯一值超过 10 个）按数值统计；否则数值字段视为分类字段。"""
    return (field_data_type(series) == "numerical"
            and series.nunique(dropna=True) > CATEGORY_MAX_DISTINCT)


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def missing_record_summary(df):
    """按记录维度统计缺失情况。"""
    total = len(df)
    with_missing = int(df.isna().any(axis=1).sum())
    return {
        "total_records": total,
        "records_with_missing": with_missing,
        "complete_records": total - with_missing,
        "missing_record_ratio": round(with_missing / total, 6) if total else 0.0,
    }


def delete_missing_records(df, how="any"):
    if how not in ("any", "all"):
        raise ValueError("删除方式必须为 any（任意缺失）或 all（全部缺失）。")
    return df.dropna(how=how).reset_index(drop=True)


def _first_mode(values):
    """返回众数；若存在多个众数，取在数据中最先出现的那个。"""
    counts = values.value_counts()
    top_count = counts.max()
    tied = set(counts[counts == top_count].index)
    for value in values:
        if value in tied:
            return value
    return None


def handle_missing_values_fill(df, column, method):
    """填充缺失值。

    method 取值: "mean"（均值）、"median"（中位数）、"mode"（众数）、
    "custom:<数值>"（自定义值，例如 "custom:0"）。
    mean / median / custom 仅适用于数值字段；mode 适用于任意字段。
    """
    require_column(df, column)
    result = df.copy()
    series = result[column]
    if method == "mode":
        non_null = series.dropna()
        if non_null.empty:
            raise ValueError("字段没有有效众数，无法填充。")
        value = _first_mode(non_null)
    elif method in ("mean", "median") or (isinstance(method, str) and method.startswith("custom:")):
        require_numeric_column(df, column)
        if method == "mean":
            value = series.mean()
        elif method == "median":
            value = series.median()
        else:
            raw = method[len("custom:"):]
            try:
                value = float(raw)
            except ValueError as exc:
                raise ValueError("自定义填充值必须为数值。") from exc
    else:
        raise ValueError(f"不支持的填充方法: {method}")
    if value is None or pd.isna(value):
        raise ValueError("字段全部为缺失值，无法计算填充值。")
    result[column] = series.fillna(value)
    return result


# ---------------------------------------------------------------------------
# 异常值检测与处理
# ---------------------------------------------------------------------------

def iqr_bounds(series):
    """返回 IQR 方法的下界与上界。"""
    values = series.dropna().astype(float)
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def zscore_series(series):
    """计算 Z-score 标准化值；标准差为 0 或无效时返回 0（缺失值保持缺失）。"""
    values = series.astype(float)
    mean = values.mean()
    std = values.std()
    if pd.isna(std) or std == 0:
        return values * 0.0
    return (values - mean) / std


def outlier_mask(df, column, method="iqr", threshold=None):
    """返回异常值布尔掩码。method 为 iqr 或 zscore（zscore 需要阈值）。"""
    require_numeric_column(df, column)
    series = df[column]
    if method == "iqr":
        lower, upper = iqr_bounds(series)
        return (series < lower) | (series > upper)
    if method == "zscore":
        if threshold is None or threshold <= 0:
            raise ValueError("Z-score 阈值必须为大于 0 的数值。")
        return zscore_series(series).abs() > threshold
    raise ValueError(f"不支持的异常检测方法: {method}")


def _bounds(series, method, threshold):
    if method == "iqr":
        return iqr_bounds(series)
    values = series.dropna().astype(float)
    mean = values.mean()
    std = values.std()
    return mean - threshold * std, mean + threshold * std


def mark_outliers(df, column, method="iqr", threshold=None):
    """新增 '<字段>_outlier' 布尔标记列。"""
    mask = outlier_mask(df, column, method, threshold)
    result = df.copy()
    result[f"{column}_outlier"] = mask.astype(bool)
    return result


def replace_outliers(df, column, method="iqr", strategy="median", threshold=None):
    """替换异常值。strategy: median / mean（使用非异常值的统计量）或 clip（截断至边界）。"""
    require_numeric_column(df, column)
    if strategy not in OUTLIER_STRATEGIES:
        raise ValueError("替换策略必须为 median、mean 或 clip。")
    result = df.copy()
    series = result[column].astype(float)
    mask = outlier_mask(result, column, method, threshold)
    if not mask.any():
        return result
    if strategy == "clip":
        lower, upper = _bounds(series, method, threshold)
        result[column] = series.clip(lower=lower, upper=upper)
        return result
    normal = series[~mask & series.notna()]
    if normal.empty:
        raise ValueError("除异常值外没有有效数据，无法计算替换值。")
    value = normal.median() if strategy == "median" else normal.mean()
    result[column] = series.mask(mask, value)
    return result


def zscore_normalize(df, column, threshold, in_place=False):
    """Z-score 标准化。新增 '<字段>_zscore' 列（in_place=True 时覆盖原字段），
    并新增 '<字段>_zscore_outlier' 标记列（|z| > threshold）。"""
    require_numeric_column(df, column)
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score 阈值必须为大于 0 的数值。")
    result = df.copy()
    z = zscore_series(result[column])
    flag = z.abs() > threshold
    if in_place:
        result[column] = z
    else:
        result[f"{column}_zscore"] = z
    result[f"{column}_zscore_outlier"] = flag.astype(bool)
    return result


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def rows_to_columns(df, key_column, value_column, delimiter=",", connector="", prefix="", suffix=""):
    """行转列：按关键字段聚合，将值字段用分隔符合并为一行。

    每个值输出为 prefix + 值 + suffix；相邻项之间使用 delimiter + connector 连接。
    """
    require_column(df, key_column)
    require_column(df, value_column)
    if key_column == value_column:
        raise ValueError("关键字段与值字段不能相同。")
    grouped = {}
    for key, value in zip(df[key_column], df[value_column]):
        if pd.isna(key):
            continue
        items = grouped.setdefault(key, [])
        if pd.isna(value):
            continue
        items.append(f"{prefix}{value}{suffix}")
    separator = delimiter + connector
    rows = [{key_column: key, value_column: separator.join(items)} for key, items in grouped.items()]
    return pd.DataFrame(rows, columns=[key_column, value_column])


def _mark_text(text, mode):
    if mode == "single":
        return f"'{text}'"
    if mode == "double":
        return f'"{text}"'
    return text


def columns_to_rows(df, columns, text_mark="none", prefix="", suffix="", connector=""):
    """列转行（逐行模式）：每行的所选字段以英文逗号连接成一条记录。

    text_mark: none / single（单引号）/ double（双引号）。
    """
    if text_mark not in TEXT_MARK_MODES:
        raise ValueError("文本标记方式必须为 none、single 或 double。")
    if not columns:
        raise ValueError("请至少选择一个字段。")
    for column in columns:
        require_column(df, column)
    separator = "," + connector
    lines = []
    for values in df[list(columns)].itertuples(index=False, name=None):
        items = []
        for value in values:
            text = "" if pd.isna(value) else str(value)
            items.append(_mark_text(f"{prefix}{text}{suffix}", text_mark))
        lines.append(separator.join(items))
    return pd.DataFrame({"result": lines})


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def replace_enum_values(df, column, mapping):
    """枚举值替换：mapping 为 {原值: 新值}，未匹配的值保持不变。"""
    require_column(df, column)
    if not mapping:
        raise ValueError("映射规则不能为空。")
    str_map = {str(key): value for key, value in mapping.items()}
    result = df.copy()

    def _replace(value):
        if pd.isna(value):
            return value
        return str_map.get(str(value), value)

    result[column] = result[column].map(_replace)
    return result


def format_numeric(df, columns, decimals=2, mode="decimal"):
    """数值格式化：decimal（小数位）、percent（百分比字符串）、scientific（科学计数法字符串）。"""
    if mode not in NUMBER_FORMAT_MODES:
        raise ValueError("数值格式必须为 decimal、percent 或 scientific。")
    if not isinstance(decimals, int) or not 0 <= decimals <= 10:
        raise ValueError("小数位数必须为 0 至 10 之间的整数。")
    result = df.copy()
    for column in columns:
        require_numeric_column(result, column)
        series = result[column]
        if mode == "decimal":
            result[column] = series.round(decimals)
        elif mode == "percent":
            result[column] = series.map(
                lambda v: None if pd.isna(v) else f"{v * 100:.{decimals}f}%")
        else:
            result[column] = series.map(
                lambda v: None if pd.isna(v) else f"{v:.{decimals}e}")
    return result


def standardize_dates(df, column):
    """日期标准化：统一输出 ISO 8601 格式（YYYY-MM-DD）；无法解析的原值保持不变。"""
    require_column(df, column)
    result = df.copy()
    original = result[column]
    parsed = pd.to_datetime(original, errors="coerce")
    formatted = parsed.dt.strftime(ISO_DATE_FORMAT)
    result[column] = formatted.where(parsed.notna(), original)
    return result


def process_strings(df, column, mode):
    """字符串处理：upper / lower / title / trim / remove_spaces / filter_special。"""
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式不合法。")
    require_column(df, column)
    result = df.copy()

    def _transform(value):
        if pd.isna(value):
            return value
        text = str(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "trim":
            return text.strip()
        if mode == "remove_spaces":
            return _SPACES_PATTERN.sub("", text)
        return _SPECIAL_CHARS_PATTERN.sub("", text)

    result[column] = result[column].map(_transform)
    return result


_RULE_LABELS = {
    "enum": "枚举值替换",
    "number": "数值格式化",
    "date": "日期标准化",
    "string": "字符串处理",
}


def describe_format_rule(rule):
    op = rule.get("op")
    if op == "enum":
        pairs = "; ".join(f"{k}={v}" for k, v in rule["mapping"].items())
        return f"{_RULE_LABELS[op]} [{rule['column']}]: {pairs}"
    if op == "number":
        return (f"{_RULE_LABELS[op]} [{', '.join(map(str, rule['columns']))}]: "
                f"小数位={rule['decimals']}, 模式={rule['mode']}")
    if op == "date":
        return f"{_RULE_LABELS[op]} [{rule['column']}]: ISO 8601 (YYYY-MM-DD)"
    if op == "string":
        return f"{_RULE_LABELS[op]} [{rule['column']}]: {rule['mode']}"
    return f"未知规则: {rule}"


def apply_format_rules(df, rules):
    """依次应用已配置的格式化规则，返回新的 DataFrame。"""
    result = df.copy()
    for rule in rules:
        op = rule.get("op")
        if op == "enum":
            result = replace_enum_values(result, rule["column"], rule["mapping"])
        elif op == "number":
            result = format_numeric(result, rule["columns"], rule["decimals"], rule["mode"])
        elif op == "date":
            result = standardize_dates(result, rule["column"])
        elif op == "string":
            result = process_strings(result, rule["column"], rule["mode"])
        else:
            raise ValueError(f"未知的格式化规则: {op}")
    return result

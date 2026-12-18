"""数据格式操作与数据内容清洗模块。"""
import re
import warnings

import pandas as pd

from analysis import as_numeric_series, iqr_bounds, iqr_outlier_mask, zscore_values

STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
NUMERIC_STYLES = ("fixed", "percent", "scientific")
QUOTE_MODES = {"none": "", "single": "'", "double": '"'}


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _check_numeric(df, column):
    _check_column(df, column)
    if as_numeric_series(df[column]) is None:
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def row_to_column(df, key_column, value_column, delimiter=",", connector="",
                  prefix="", suffix=""):
    """行转列：按聚合键分组，将值字段合并为一个单元格。

    delimiter 为值之间的分隔符；connector 为分隔符两侧的中间连接符；
    prefix / suffix 为每个值的前缀与后缀文本。
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    sep = f"{connector}{delimiter}{connector}"

    def _join(values):
        items = [f"{prefix}{v}{suffix}" for v in values if pd.notna(v)]
        return sep.join(items)

    grouped = df.groupby(key_column, sort=False)[value_column].apply(_join)
    result = grouped.reset_index()
    result.columns = [key_column, f"{value_column}_合并"]
    return result


def column_to_row(df, column, quote="none", prefix="", suffix=""):
    """列转行：按英文逗号拆分字段值，每个子项生成一行，其它字段保持不变。

    quote 取 none / single / double，表示文本标记方式。
    """
    _check_column(df, column)
    if quote not in QUOTE_MODES:
        raise ValueError("文本标记只能为 none（不标记）/ single（单引号）/ double（双引号）。")
    q = QUOTE_MODES[quote]
    records = []
    for _, row in df.iterrows():
        raw = row[column]
        if pd.isna(raw):
            items = [None]
        else:
            items = [x.strip() for x in str(raw).split(",")]
            items = [x for x in items if x != ""] or [None]
        for item in items:
            rec = row.to_dict()
            if item is None:
                rec[column] = None
            else:
                rec[column] = f"{prefix}{q}{item}{q}{suffix}"
            records.append(rec)
    return pd.DataFrame(records, columns=list(df.columns))


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def parse_mapping_text(text):
    """解析用户输入的映射文本，格式为 键=值,键=值。"""
    mapping = {}
    for pair in str(text).split(","):
        if not pair.strip():
            continue
        if "=" not in pair:
            raise ValueError(f"映射格式错误：'{pair.strip()}'，应为 键=值 形式。")
        key, value = pair.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError("映射的键不能为空。")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("映射规则为空，请至少输入一组 键=值。")
    return mapping


def _enum_key(v):
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def replace_enum_values(df, column, mapping):
    """枚举值替换：按 mapping 字典替换字段中的值。"""
    _check_column(df, column)
    result = df.copy()
    str_map = {str(k): v for k, v in mapping.items()}

    def _rep(v):
        if pd.isna(v):
            return v
        return str_map.get(_enum_key(v), v)

    result[column] = result[column].map(_rep)
    return result


def format_numeric(df, column, decimals=2, style="fixed"):
    """数值格式化：固定小数位 / 百分比 / 科学计数法。"""
    _check_numeric(df, column)
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为不小于 0 的整数。")
    if style not in NUMERIC_STYLES:
        raise ValueError("数值格式只能为 fixed（固定小数）/ percent（百分比）/ scientific（科学计数法）。")
    result = df.copy()
    s = as_numeric_series(result[column])
    if style == "fixed":
        result[column] = s.round(decimals)
    elif style == "percent":
        result[column] = s.map(
            lambda v: f"{v * 100:.{decimals}f}%" if pd.notna(v) else v)
    else:
        result[column] = s.map(
            lambda v: f"{v:.{decimals}e}" if pd.notna(v) else v)
    return result


def standardize_dates(df, column, input_format=None):
    """日期标准化：统一输出 ISO 8601 格式（YYYY-MM-DD）。无法解析的原值保留。"""
    _check_column(df, column)
    result = df.copy()
    s = result[column]
    if pd.api.types.is_datetime64_any_dtype(s):
        parsed = s
    else:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            if input_format:
                parsed = pd.to_datetime(s, format=input_format, errors="coerce")
            else:
                parsed = pd.to_datetime(s, errors="coerce")
    iso = parsed.dt.strftime("%Y-%m-%d")
    result[column] = iso.where(parsed.notna(), s)
    return result


def _filter_special(text):
    return re.sub(r"[^\w\s]", "", text)


def process_strings(df, column, mode="strip"):
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效，可选：" + " / ".join(STRING_MODES))
    funcs = {
        "upper": lambda t: t.upper(),
        "lower": lambda t: t.lower(),
        "title": lambda t: t.title(),
        "strip": lambda t: t.strip(),
        "remove_spaces": lambda t: "".join(t.split()),
        "filter_special": _filter_special,
    }
    fn = funcs[mode]
    result = df.copy()
    result[column] = result[column].map(
        lambda v: fn(v) if isinstance(v, str) else v)
    return result


def apply_format_rules(df, rules):
    """依次应用已配置的格式规则。rules 为规则字典列表。"""
    result = df.copy()
    for rule in rules or []:
        op = rule.get("op")
        col = rule.get("column")
        if op == "enum":
            result = replace_enum_values(result, col, rule["mapping"])
        elif op == "numeric":
            result = format_numeric(result, col, rule.get("decimals", 2), rule.get("style", "fixed"))
        elif op == "date":
            result = standardize_dates(result, col, rule.get("input_format"))
        elif op == "string":
            result = process_strings(result, col, rule.get("mode", "strip"))
        else:
            raise ValueError(f"未知的格式规则: {op}")
    return result


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def _mode_first_appearance(valid):
    """计算众数：出现次数最多者；次数相同时取在数据中最先出现的值。"""
    counts = valid.value_counts()
    max_count = counts.max()
    candidates = set(counts[counts == max_count].index)
    for v in valid:
        if v in candidates:
            return v
    return None


def handle_missing_values_fill(df, column, method):
    """缺失值填充（仅数值字段）。

    method 取值：'mean'（均值）、'median'（中位数）、'mode'（众数）、
    'custom:<数值>'（自定义值）。返回填充后的 DataFrame。
    """
    _check_numeric(df, column)
    result = df.copy()
    s = as_numeric_series(result[column]).astype(float)
    m = str(method).strip().lower()
    if m == "mean":
        value = s.mean()
    elif m == "median":
        value = s.median()
    elif m == "mode":
        valid = s.dropna()
        if valid.empty:
            raise ValueError("该字段没有有效数据，无法计算众数。")
        value = _mode_first_appearance(valid)
    elif m.startswith("custom:"):
        try:
            value = float(m[len("custom:"):])
        except ValueError:
            raise ValueError("自定义填充值必须为数值。")
    else:
        raise ValueError("不支持的填充方法，可选：mean / median / mode / custom:<数值>。")
    if value is None or pd.isna(value):
        raise ValueError("无法计算填充值（字段可能全部为缺失值）。")
    result[column] = s.fillna(value)
    return result


def delete_missing_records(df, columns=None):
    """删除含缺失值的记录；columns 为空时检查全部字段。"""
    if columns:
        for c in columns:
            _check_column(df, c)
    subset = list(columns) if columns else None
    return df.dropna(subset=subset).reset_index(drop=True)


# ---------------------------------------------------------------------------
# 异常值处理
# ---------------------------------------------------------------------------

def mark_outliers_iqr(df, column):
    """使用 IQR 算法在新列中标记异常值（True 为异常）。"""
    mask = iqr_outlier_mask(df, column)
    result = df.copy()
    result[f"{column}_异常标记"] = mask
    return result


def replace_outliers_iqr(df, column, strategy="median"):
    """使用 IQR 识别异常值并替换。

    strategy: 'median' 用非异常值的中位数替换；'clip' 截断到 IQR 边界。
    """
    _check_numeric(df, column)
    mask = iqr_outlier_mask(df, column)
    lower, upper = iqr_bounds(df[column])
    result = df.copy()
    if strategy == "median":
        normal = df[column][~mask]
        if normal.empty:
            raise ValueError("无法计算替换值：没有非异常数据。")
        value = normal.median()
        result[column] = df[column].astype(float)
        result.loc[mask, column] = value
    elif strategy == "clip":
        result[column] = df[column].clip(lower, upper)
    else:
        raise ValueError("替换策略只能为 median（中位数）或 clip（边界截断）。")
    return result


def zscore_transform(df, column, threshold):
    """Z-score 标准化转换：新增 Z 分数列与按阈值的异常标记列。"""
    _check_numeric(df, column)
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score 阈值必须为大于 0 的数值。")
    result = df.copy()
    z = zscore_values(df[column])
    result[f"{column}_Z分数"] = z.round(4)
    result[f"{column}_Z异常标记"] = (z.abs() > threshold).fillna(False).astype(bool)
    return result

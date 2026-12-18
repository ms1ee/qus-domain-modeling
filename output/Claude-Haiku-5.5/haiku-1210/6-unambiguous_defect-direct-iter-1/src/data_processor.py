"""数据格式操作、缺失值与异常值处理、数据拆分与导出。"""
import os
import re
import warnings

import numpy as np
import pandas as pd

import analysis

FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
NUMERIC_FORMAT_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
QUOTE_MODES = ("none", "all", "text")
OUTLIER_ACTIONS = ("mark", "replace", "remove")
ISO_DATE_FORMAT = "%Y-%m-%d"
DELIMITER_OPTIONS = [
    (",", "逗号 ,"),
    ("，", "中文逗号 ，"),
    (";", "分号 ;"),
    ("；", "中文分号 ；"),
    ("\t", "制表符 Tab"),
    (" ", "空格"),
]
DELIMITER_LABELS = dict(DELIMITER_OPTIONS)


def _ensure_dataframe(df):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("参数 df 必须为 pandas.DataFrame 类型。")


def _ensure_columns(df, columns):
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise KeyError(f"字段不存在：{'、'.join(str(c) for c in missing)}")


def _ensure_numeric(df, column):
    if not analysis.is_numeric_column(df, column):
        raise ValueError(f"字段“{column}”不是数值字段，无法执行该操作。")


# ---------------------------------------------------------------- 缺失值处理

def handle_missing_values_fill(df, column, method):
    """使用指定方法填充字段缺失值，返回填充后的 DataFrame（原数据不变）。
    method 可选：mean（均值）、median（中位数）、mode（众数）、zero（0）、ffill（前向）、bfill（后向）。
    """
    _ensure_dataframe(df)
    _ensure_columns(df, [column])
    if not isinstance(method, str) or method.strip().lower() not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}。可选：{'、'.join(FILL_METHODS)}")
    method = method.strip().lower()
    if method in ("mean", "median", "zero"):
        _ensure_numeric(df, column)
    result = df.copy()
    series = result[column]
    if method != "zero" and series.dropna().empty:
        raise ValueError("该字段全部为缺失值，无法计算填充值。")
    if method == "mean":
        result[column] = series.fillna(series.mean())
    elif method == "median":
        result[column] = series.fillna(series.median())
    elif method == "zero":
        result[column] = series.fillna(0)
    elif method == "mode":
        result[column] = series.fillna(series.dropna().mode().iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    return result


def delete_missing(df, how="any", subset=None):
    """删除缺失值记录。how: any（任一缺失即删除）或 all（全部缺失才删除）。"""
    _ensure_dataframe(df)
    if how not in ("any", "all"):
        raise ValueError("删除规则必须为 any 或 all。")
    if subset:
        _ensure_columns(df, subset)
    result = df.dropna(how=how, subset=list(subset) if subset else None)
    return result.reset_index(drop=True)


def field_missing_table(df):
    """字段维度缺失统计。"""
    _ensure_dataframe(df)
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append({
            "字段名": col,
            "缺失数量": missing,
            "缺失比例": missing / total if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "缺失数量", "缺失比例"])


def record_missing_table(df):
    """记录维度缺失统计：按每条记录的缺失字段数分组计数。"""
    _ensure_dataframe(df)
    total = len(df)
    dist = df.isna().sum(axis=1).value_counts().sort_index()
    rows = [{
        "缺失字段数": int(k),
        "记录数": int(v),
        "记录占比": v / total if total else 0.0,
    } for k, v in dist.items()]
    return pd.DataFrame(rows, columns=["缺失字段数", "记录数", "记录占比"])


# ---------------------------------------------------------------- 异常值处理

def handle_outliers(df, column, action):
    """基于 IQR 边界处理数值异常值。
    action: mark（新增异常标记列）、replace（截断至边界）、remove（删除异常记录）。
    """
    _ensure_dataframe(df)
    _ensure_columns(df, [column])
    _ensure_numeric(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式必须为 mark、replace 或 remove。")
    series = df[column]
    low, high, _, _ = analysis.iqr_bounds(series)
    mask = (series < low) | (series > high)
    if action == "mark":
        result = df.copy()
        result[f"{column}_异常标记"] = mask
    elif action == "replace":
        result = df.copy()
        result[column] = series.clip(lower=low, upper=high)
    else:
        result = df[~mask].reset_index(drop=True)
    return result


# ---------------------------------------------------------------- 行列转换

def detect_delimiter(series):
    """自动识别字段中最常见的分隔符（逗号/分号/空格/Tab 等）。"""
    values = series.dropna().astype(str)
    best = ","
    best_count = 0
    for delim, _ in DELIMITER_OPTIONS:
        count = int(values.str.count(re.escape(delim)).sum())
        if count > best_count:
            best, best_count = delim, count
    return best


def split_items(value, delimiter):
    """按分隔符拆分单元格内容，去除空白项。"""
    if pd.isna(value):
        return []
    text = str(value)
    if delimiter == " ":
        parts = re.split(r"\s+", text.strip())
    else:
        parts = text.split(delimiter)
    return [p.strip() for p in parts if p.strip() != ""]


def quote_item(item, mode):
    """按文本标记模式为项目添加双引号。"""
    if mode == "none":
        return item
    if mode == "text":
        try:
            float(item.replace(",", ""))
            return item
        except ValueError:
            pass
    escaped = item.replace('"', '""')
    return f'"{escaped}"'


def rows_to_columns(df, key_columns, value_columns, connector="", prefix="", suffix=""):
    """行转列：按聚合关键字段分组，将值字段用连接符合并为一行，并可添加前后缀。"""
    _ensure_dataframe(df)
    keys = list(key_columns)
    values = list(value_columns)
    if not keys or not values:
        raise ValueError("请至少指定一个聚合关键字段和一个值字段。")
    if set(keys) & set(values):
        raise ValueError("聚合关键字段与值字段不能重复。")
    _ensure_columns(df, keys + values)
    work = df[keys + values].copy()
    for col in values:
        work[col] = work[col].map(lambda v: "" if pd.isna(v) else f"{prefix}{v}{suffix}")

    def join_values(series):
        return connector.join(x for x in series if x != "")

    grouped = work.groupby(keys, sort=False, dropna=False)[values].agg(join_values)
    return grouped.reset_index()


def columns_to_rows(df, column, delimiter=None, prefix="", suffix="", quote_mode="none"):
    """列转行：按分隔符拆分字段内容为多行（delimiter 为 None 时自动识别），并可添加前后缀及引号。"""
    _ensure_dataframe(df)
    _ensure_columns(df, [column])
    if quote_mode not in QUOTE_MODES:
        raise ValueError("文本标记模式必须为 none、all 或 text。")
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
    result = df.copy()
    result[column] = result[column].map(lambda v: split_items(v, delimiter))
    result = result.explode(column, ignore_index=True)
    result = result[result[column].notna()].reset_index(drop=True)
    result[column] = result[column].map(
        lambda v: quote_item(f"{prefix}{v}{suffix}", quote_mode))
    return result


# ---------------------------------------------------------------- 数据格式化

def load_mapping_file(path):
    """读取枚举值映射表：首行为表头，第一列为原值，第二列为替换值。"""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    elif ext == ".csv":
        table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    else:
        raise ValueError("映射文件仅支持 .xlsx、.xls 或 .csv 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、替换值）。")
    mapping = {}
    for raw_key, raw_value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(raw_key):
            continue
        key = str(raw_key).strip()
        if key == "":
            continue
        value = "" if pd.isna(raw_value) else str(raw_value).strip()
        if key in mapping and mapping[key] != value:
            raise ValueError(f"映射表中原值“{key}”存在冲突的替换值。")
        mapping[key] = value
    if not mapping:
        raise ValueError("映射表中没有有效的映射规则。")
    return mapping


def replace_enum(df, column, mapping):
    """枚举值替换：未在映射表中的值保持不变。"""
    _ensure_dataframe(df)
    _ensure_columns(df, [column])

    def _map(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result = df.copy()
    result[column] = result[column].map(_map)
    return result


def format_numeric(df, column, mode="decimal", decimals=2):
    """数值格式化：decimal（保留小数位）、percent（百分比）、scientific（科学计数法）。"""
    _ensure_dataframe(df)
    _ensure_columns(df, [column])
    _ensure_numeric(df, column)
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError("数值格式类型必须为 decimal、percent 或 scientific。")
    if not isinstance(decimals, int) or not 0 <= decimals <= 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数。")
    series = df[column].astype(float)
    result = df.copy()
    if mode == "decimal":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = series.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%")
    else:
        result[column] = series.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}e}")
    return result


def standardize_dates(df, column, fmt=ISO_DATE_FORMAT):
    """日期标准化：默认输出 ISO 8601（YYYY-MM-DD），也支持自定义 strftime 格式。无法解析的值保持原样。"""
    _ensure_dataframe(df)
    _ensure_columns(df, [column])
    if fmt in ("iso", "ISO", "ISO8601"):
        fmt = ISO_DATE_FORMAT
    if not isinstance(fmt, str) or not fmt.strip():
        raise ValueError("日期格式不能为空。")
    try:
        pd.Timestamp(2000, 1, 1).strftime(fmt)
    except ValueError as exc:
        raise ValueError(f"无效的日期格式：{fmt}") from exc
    series = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    valid = parsed.notna()
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(valid, series)
    return result


def _apply_string_mode(value, mode):
    if not isinstance(value, str):
        return value
    if mode == "upper":
        return value.upper()
    if mode == "lower":
        return value.lower()
    if mode == "title":
        return value.title()
    if mode == "strip":
        return value.strip()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", value)
    return re.sub(r"[^\w\s]", "", value).strip()


def string_process(df, column, mode):
    """字符串处理：大小写转换、去空格、特殊字符过滤。"""
    _ensure_dataframe(df)
    _ensure_columns(df, [column])
    if mode not in STRING_MODES:
        raise ValueError(f"字符串处理模式必须为：{'、'.join(STRING_MODES)}")
    result = df.copy()
    result[column] = result[column].map(lambda v: _apply_string_mode(v, mode))
    return result


def apply_format_rules(df, rules):
    """依次应用已配置的格式化规则（用于导出）。字段不存在的规则将被跳过。"""
    _ensure_dataframe(df)
    result = df
    for rule in rules or []:
        rtype = rule.get("type")
        column = rule.get("column")
        if column not in result.columns:
            continue
        if rtype == "enum":
            result = replace_enum(result, column, rule["mapping"])
        elif rtype == "numeric":
            result = format_numeric(result, column, rule.get("mode", "decimal"),
                                    rule.get("decimals", 2))
        elif rtype == "date":
            result = standardize_dates(result, column, rule.get("fmt", ISO_DATE_FORMAT))
        elif rtype == "string":
            result = string_process(result, column, rule.get("mode", "strip"))
        else:
            raise ValueError(f"未知的格式规则类型：{rtype}")
    return result


# ---------------------------------------------------------------- 拆分与导出

def split_by_column(df, column):
    """按分类字段取值拆分数据，返回 {取值字符串: DataFrame}。"""
    _ensure_dataframe(df)
    _ensure_columns(df, [column])
    groups = {}
    for key, sub in df.groupby(column, sort=False, dropna=False):
        name = "缺失值" if pd.isna(key) else str(key)
        unique = name
        idx = 2
        while unique in groups:
            unique = f"{name}_{idx}"
            idx += 1
        groups[unique] = sub.reset_index(drop=True)
    if not groups:
        raise ValueError("数据为空，无法拆分。")
    return groups


def sanitize_sheet_name(name, used):
    """将字段值转换为合法的 Excel 工作表名：去除非法字符，限制 31 字符，保证唯一。"""
    cleaned = re.sub(r"[\[\]:*?/\\]", "_", str(name)).strip().strip("'")
    if not cleaned:
        cleaned = "Sheet"
    cleaned = cleaned[:31]
    candidate = cleaned
    idx = 1
    lowered = {u.lower() for u in used}
    while candidate.lower() in lowered:
        suffix = f"_{idx}"
        candidate = cleaned[:31 - len(suffix)] + suffix
        idx += 1
    used.add(candidate)
    return candidate


def sanitize_filename(name):
    """将字段值转换为合法的文件名。"""
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name)).strip("._")
    return (cleaned or "未命名")[:100]


def _unique_filename(base, used, ext):
    name = f"{base}{ext}"
    idx = 2
    while name.lower() in used:
        name = f"{base}_{idx}{ext}"
        idx += 1
    used.add(name.lower())
    return name


def export_split_excel(groups, out_dir, rules=None):
    """将每个拆分组导出为独立 Excel 文件，工作表名使用合法化后的字段值。返回文件路径列表。"""
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    used = set()
    for key, sub in groups.items():
        data = apply_format_rules(sub, rules) if rules else sub
        filename = _unique_filename(sanitize_filename(key), used, ".xlsx")
        path = os.path.join(out_dir, filename)
        sheet = sanitize_sheet_name(key, set())
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_csv_batch(groups, out_dir, rules=None, encoding="utf-8-sig", sep=","):
    """批量导出为 CSV 文件。返回文件路径列表。"""
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    used = set()
    for key, sub in groups.items():
        data = apply_format_rules(sub, rules) if rules else sub
        filename = _unique_filename(sanitize_filename(key), used, ".csv")
        path = os.path.join(out_dir, filename)
        data.to_csv(path, index=False, encoding=encoding, sep=sep)
        paths.append(path)
    return paths

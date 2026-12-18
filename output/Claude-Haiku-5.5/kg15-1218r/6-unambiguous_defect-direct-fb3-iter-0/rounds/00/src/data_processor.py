"""数据格式操作与清洗预处理模块：行列转换、枚举替换、数值/日期/字符串格式化、缺失值处理。"""
import os
import re

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

DELIMITER_LABELS = {
    ",": "逗号(,)",
    ";": "分号(;)",
    " ": "空格",
    "\t": "制表符(Tab)",
}

QUOTE_MODE_LABELS = {
    "none": "不加文本标记",
    "double": "双引号 \"文本\"",
    "single": "单引号 '文本'",
    "double_escape": "双引号并转义内部双引号",
}

MISSING_FILL_METHODS = {
    "mean": "均值（数值型）",
    "median": "中位数（数值型）",
    "mode": "众数",
    "zero": "填充 0（数值型）",
    "unknown": "填充 '未知'",
    "ffill": "向前填充",
    "bfill": "向后填充",
}

_SPECIAL_CHAR_PATTERN = re.compile(r"[^\w\u4e00-\u9fff]")


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")


def _check_numeric(df: pd.DataFrame, column: str) -> None:
    _check_column(df, column)
    if not ptypes.is_numeric_dtype(df[column]) or ptypes.is_bool_dtype(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段")


def _normalize_key(value) -> str:
    """统一映射键的字符串形式（如 Excel 中的 1.0 视为 '1'）。"""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """按指定方法填充字段缺失值，返回填充后的新 DataFrame。"""
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    if method in ("mean", "median"):
        _check_numeric(df, column)
        fill_value = series.mean() if method == "mean" else series.median()
        result[column] = series.fillna(fill_value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError(f"字段 '{column}' 没有可用的众数")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        _check_numeric(df, column)
        result[column] = series.fillna(0)
    elif method == "unknown":
        result[column] = series.fillna("未知")
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    else:
        raise ValueError(f"不支持的填充方法: {method}")
    return result


def fill_missing_constant(df: pd.DataFrame, column: str, value) -> pd.DataFrame:
    """使用用户指定的常量填充字段缺失值。"""
    _check_column(df, column)
    result = df.copy()
    result[column] = result[column].fillna(value)
    return result


def delete_missing(df: pd.DataFrame, columns: list = None, how: str = "any") -> pd.DataFrame:
    """删除含缺失值的记录。columns 为空时针对全部字段。"""
    if columns:
        for c in columns:
            _check_column(df, c)
    return df.dropna(subset=columns or None, how=how).reset_index(drop=True)


def missing_statistics(df: pd.DataFrame):
    """返回 (字段维度缺失统计, 记录维度缺失统计) 两个 DataFrame。"""
    total = len(df)
    field_rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        field_rows.append({
            "字段名": str(col),
            "缺失数": missing,
            "缺失比例(%)": round(missing / total * 100, 2) if total else 0.0,
        })
    field_df = pd.DataFrame(field_rows, columns=["字段名", "缺失数", "缺失比例(%)"])

    missing_per_row = df.isna().sum(axis=1)
    complete = int((missing_per_row == 0).sum())
    incomplete = total - complete
    record_df = pd.DataFrame([
        {"指标": "总记录数", "数值": total},
        {"指标": "完整记录数", "数值": complete},
        {"指标": "含缺失值记录数", "数值": incomplete},
        {"指标": "含缺失值记录比例(%)", "数值": round(incomplete / total * 100, 2) if total else 0.0},
    ], columns=["指标", "数值"])
    return field_df, record_df


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def row_to_column(df: pd.DataFrame, key_columns: list, value_column: str,
                  connector: str = ",", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """行转列：按关键字段聚合，将值字段的多行值用连接符合并为一个单元格。"""
    if not key_columns:
        raise ValueError("请至少指定一个聚合关键字段")
    if value_column in key_columns:
        raise ValueError("值字段不能同时作为关键字段")
    for c in list(key_columns) + [value_column]:
        _check_column(df, c)

    def join_values(values):
        texts = [f"{prefix}{str(v).strip()}{suffix}" for v in values if not pd.isna(v)]
        return connector.join(texts)

    grouped = df.groupby(list(key_columns), sort=False, dropna=False)[value_column].apply(join_values)
    return grouped.reset_index()


def detect_delimiter(series: pd.Series) -> str:
    """自动识别字段中最常见的分隔符（逗号/分号/空格/Tab）。"""
    sample = series.dropna().astype(str).head(500)
    best, best_count = ",", 0
    for delimiter in DELIMITER_LABELS:
        count = sum(text.count(delimiter) for text in sample)
        if count > best_count:
            best, best_count = delimiter, count
    return best


def _split_text(value, delimiter: str) -> list:
    if pd.isna(value):
        return []
    return [p.strip() for p in str(value).split(delimiter) if p.strip() != ""]


def quote_text(text: str, mode: str) -> str:
    """按文本标记模式包裹文本。"""
    if mode == "double":
        return f'"{text}"'
    if mode == "single":
        return f"'{text}'"
    if mode == "double_escape":
        return '"' + text.replace('"', '""') + '"'
    return text


def column_to_row(df: pd.DataFrame, column: str, delimiter: str = None,
                  prefix: str = "", suffix: str = "", quote_mode: str = "none") -> pd.DataFrame:
    """列转行：按分隔符拆分字段值并逐行展开，可添加前后缀与文本标记。"""
    _check_column(df, column)
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
    work = df.copy()
    work[column] = work[column].apply(lambda v: _split_text(v, delimiter))
    exploded = work.explode(column, ignore_index=True)
    exploded = exploded[exploded[column].notna()].reset_index(drop=True)
    exploded[column] = exploded[column].map(
        lambda t: quote_text(f"{prefix}{t}{suffix}", quote_mode))
    return exploded


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def load_mapping_file(path: str) -> dict:
    """读取枚举映射文件：首行为表头，前两列分别为原值与新值。"""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        mapping_df = pd.read_excel(path)
    elif ext == ".csv":
        mapping_df = pd.read_csv(path, encoding="utf-8-sig")
    else:
        raise ValueError("映射文件仅支持 .xlsx/.xls/.csv 格式")
    if mapping_df.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、新值）")
    mapping = {}
    for _, row in mapping_df.iloc[:, :2].iterrows():
        if pd.isna(row.iloc[0]):
            continue
        mapping[_normalize_key(row.iloc[0])] = row.iloc[1]
    if not mapping:
        raise ValueError("映射文件中没有有效的映射记录")
    return mapping


def replace_enum(df: pd.DataFrame, column: str, mapping: dict) -> pd.DataFrame:
    """枚举值替换：根据映射表替换字段中的值，未匹配的保持原样。"""
    _check_column(df, column)
    result = df.copy()

    def repl(value):
        if pd.isna(value):
            return value
        return mapping.get(_normalize_key(value), value)

    result[column] = result[column].map(repl)
    return result


def format_numeric(df: pd.DataFrame, column: str, mode: str = "decimal", decimals: int = 2) -> pd.DataFrame:
    """数值格式化：decimal(四舍五入)、percent(百分比字符串)、scientific(科学计数法字符串)。"""
    _check_numeric(df, column)
    if decimals < 0:
        raise ValueError("小数位数不能为负数")
    result = df.copy()
    series = result[column]
    if mode == "decimal":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = series.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%")
    elif mode == "scientific":
        result[column] = series.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}e}")
    else:
        raise ValueError(f"不支持的数值格式化方式: {mode}")
    return result


def standardize_dates(df: pd.DataFrame, column: str, fmt: str = "%Y-%m-%d") -> pd.DataFrame:
    """日期标准化：统一输出为指定格式（默认 ISO 8601），无法解析的值保持原样。"""
    _check_column(df, column)
    result = df.copy()
    original = result[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result[column] = formatted.where(parsed.notna(), original)
    return result


def _transform_string(text, mode: str):
    if pd.isna(text):
        return np.nan
    t = str(text)
    if mode == "upper":
        return t.upper()
    if mode == "lower":
        return t.lower()
    if mode == "title":
        return t.title()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", t)
    if mode == "trim":
        return re.sub(r"\s+", " ", t).strip()
    if mode == "filter_special":
        return _SPECIAL_CHAR_PATTERN.sub("", t)
    raise ValueError(f"不支持的字符串处理方式: {mode}")


def process_string(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、空格删除、特殊字符过滤。"""
    _check_column(df, column)
    valid = {"upper", "lower", "title", "remove_spaces", "trim", "filter_special"}
    if mode not in valid:
        raise ValueError(f"不支持的字符串处理方式: {mode}")
    result = df.copy()
    result[column] = result[column].map(lambda v: _transform_string(v, mode))
    return result


def apply_rule(df: pd.DataFrame, rule: dict) -> pd.DataFrame:
    """应用单条格式规则。规则为字典，type 取值 enum / numeric / date / string。"""
    kind = rule["type"]
    if kind == "enum":
        return replace_enum(df, rule["column"], rule["mapping"])
    if kind == "numeric":
        return format_numeric(df, rule["column"], rule["mode"], rule["decimals"])
    if kind == "date":
        return standardize_dates(df, rule["column"], rule["format"])
    if kind == "string":
        return process_string(df, rule["column"], rule["mode"])
    raise ValueError(f"未知的格式规则类型: {kind}")


def apply_rules(df: pd.DataFrame, rules: list) -> pd.DataFrame:
    """依次应用多条格式规则。"""
    result = df
    for rule in rules or []:
        result = apply_rule(result, rule)
    return result

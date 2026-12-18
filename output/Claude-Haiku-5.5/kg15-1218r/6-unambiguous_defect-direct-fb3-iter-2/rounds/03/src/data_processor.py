"""数据格式操作（行列转换、枚举替换、数值/日期/字符串格式化）、缺失值与异常值处理。"""

import os
import re
import warnings
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

import analysis

FILL_METHODS = {
    "mean": "均值（仅数值型）",
    "median": "中位数（仅数值型）",
    "mode": "众数",
    "zero": "填充为 0（仅数值型）",
    "ffill": "前向填充",
    "bfill": "后向填充",
}
DELIMITERS = {",": "逗号", ";": "分号", " ": "空格", "\t": "制表符"}
QUOTE_MODES = {"none": "不加标记", "double": "双引号", "single": "单引号", "bracket": "方括号"}
DATE_FORMATS = {"iso": "%Y-%m-%d", "iso_datetime": "%Y-%m-%dT%H:%M:%S", "cn": "%Y年%m月%d日"}
STRING_MODES = {
    "upper": "转为大写",
    "lower": "转为小写",
    "title": "首字母大写",
    "trim": "去除首尾空格",
    "remove_space": "去除所有空格",
    "filter_special": "过滤特殊字符",
}
NUMERIC_MODES = ("decimal", "percent", "scientific")


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


# ---------------------------------------------------------------- 行列转换

def detect_delimiter(series: pd.Series) -> str:
    """自动识别字段中最常见的分隔符（逗号/分号/空格/Tab）。"""
    counts = {d: 0 for d in DELIMITERS}
    for value in series.dropna().astype(str).head(1000):
        for d in DELIMITERS:
            counts[d] += value.count(d)
    best = max(counts, key=counts.get)
    if counts[best] == 0:
        raise ValueError("无法自动识别分隔符，请手动指定分隔符")
    return best


def apply_quote(text: str, mode: str) -> str:
    """按文本标记模式为文本加引号。"""
    if mode == "double":
        return '"' + text.replace('"', '""') + '"'
    if mode == "single":
        return "'" + text.replace("'", "''") + "'"
    if mode == "bracket":
        return f"[{text}]"
    return text


def split_column_to_rows(df: pd.DataFrame, column: str, delimiter: str = "auto",
                         quote_mode: str = "none", prefix: str = "", suffix: str = "",
                         connector=None) -> pd.DataFrame:
    """列转行（行式拆分）：按分隔符将一个字段拆分为多行。
    每个元素按 prefix + 引号标记 + suffix 格式化；若给定 connector，则额外生成“合并值”列。"""
    _check_column(df, column)
    if quote_mode not in QUOTE_MODES:
        raise ValueError("不支持的文本标记方式")
    if delimiter == "auto":
        delimiter = detect_delimiter(df[column])
    if not delimiter:
        raise ValueError("分隔符不能为空")
    other_cols = [c for c in df.columns if c != column]
    out_cols = other_cols + [column, "序号"] + (["合并值"] if connector is not None else [])
    records: List[Dict[str, Any]] = []
    for _, row in df.iterrows():
        raw = row[column]
        if pd.isna(raw):
            items: List[str] = []
        else:
            text = str(raw)
            parts = text.split() if delimiter.isspace() else text.split(delimiter)
            items = [p.strip() for p in parts if p.strip()]
        formatted = [f"{prefix}{apply_quote(item, quote_mode)}{suffix}" for item in items]
        base = {c: row[c] for c in other_cols}
        if not formatted:
            rec = dict(base)
            rec[column] = np.nan
            rec["序号"] = np.nan
            if connector is not None:
                rec["合并值"] = ""
            records.append(rec)
            continue
        merged = connector.join(formatted) if connector is not None else None
        for i, item in enumerate(formatted, 1):
            rec = dict(base)
            rec[column] = item
            rec["序号"] = i
            if connector is not None:
                rec["合并值"] = merged
            records.append(rec)
    return pd.DataFrame(records, columns=out_cols)


def _group_values(df: pd.DataFrame, key_column: str, value_column: str) -> Dict[Any, List[Any]]:
    keys = df[key_column].where(df[key_column].notna(), "(空)")
    groups: Dict[Any, List[Any]] = {}
    for key, value in zip(keys, df[value_column]):
        groups.setdefault(key, []).append(value)
    return groups


def rows_to_columns(df: pd.DataFrame, key_column: str, value_column: str,
                    prefix: str = "", suffix: str = "", connector: str = "_") -> pd.DataFrame:
    """行转列（透视）：按聚合键分组，同一键下的多个值依次展开为多列。
    新列名为 prefix + 值字段名 + connector + 序号 + suffix。"""
    _check_column(df, key_column)
    _check_column(df, value_column)
    groups = _group_values(df, key_column, value_column)
    width = max((len(v) for v in groups.values()), default=0)
    col_names = [f"{prefix}{value_column}{connector}{i}{suffix}" for i in range(1, width + 1)]
    records = []
    for key, values in groups.items():
        rec = {key_column: key}
        for i, name in enumerate(col_names):
            rec[name] = values[i] if i < len(values) else np.nan
        records.append(rec)
    return pd.DataFrame(records, columns=[key_column] + col_names)


def join_values_by_key(df: pd.DataFrame, key_column: str, value_column: str,
                       connector: str = ",", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """行转列（合并）：按聚合键分组，将同一键下的值用连接符合并为一个字符串。"""
    _check_column(df, key_column)
    _check_column(df, value_column)
    groups = _group_values(df, key_column, value_column)
    merged_col = f"{value_column}_合并"
    records = []
    for key, values in groups.items():
        texts = [f"{prefix}{v}{suffix}" for v in values if not pd.isna(v)]
        records.append({key_column: key, merged_col: connector.join(texts)})
    return pd.DataFrame(records, columns=[key_column, merged_col])


# ---------------------------------------------------------------- 格式化

def load_mapping_file(path: str) -> Dict[str, str]:
    """读取枚举映射表（CSV/XLSX），第一列为原值，第二列为替换值。"""
    path = path.strip().strip('"').strip("'")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        try:
            df = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        except UnicodeDecodeError:
            df = pd.read_csv(path, dtype=str, encoding="gbk")
    elif ext in (".xlsx", ".xls"):
        df = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 .csv 或 .xlsx 格式")
    if df.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、替换值")
    mapping: Dict[str, str] = {}
    for old, new in zip(df.iloc[:, 0], df.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射表为空")
    return mapping


def _key_text(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def replace_by_mapping(df: pd.DataFrame, column: str, mapping: Dict[str, Any]) -> pd.DataFrame:
    """枚举值替换：按映射表替换字段中的值，未命中的保持原样。"""
    _check_column(df, column)
    normalized = {str(k).strip(): v for k, v in mapping.items()}
    result = df.copy()

    def _replace(v):
        if pd.isna(v):
            return v
        return normalized.get(_key_text(v), v)

    result[column] = df[column].map(_replace)
    return result


def format_numeric(df: pd.DataFrame, column: str, mode: str = "decimal",
                   decimals: int = 2) -> pd.DataFrame:
    """数值格式化：decimal 小数修约；percent 百分比字符串；scientific 科学计数法字符串。"""
    _check_column(df, column)
    if mode not in NUMERIC_MODES:
        raise ValueError("数值格式只能是 decimal、percent 或 scientific")
    if not 0 <= decimals <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间")
    num = analysis.numeric_series(df[column])
    if num is None:
        raise ValueError(f"字段 {column} 不是数值型字段")
    result = df.copy()
    if mode == "decimal":
        result[column] = num.round(decimals)
    elif mode == "percent":
        result[column] = num.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%")
    else:
        result[column] = num.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}e}")
    return result


def standardize_dates(df: pd.DataFrame, column: str, fmt: str = "iso") -> pd.DataFrame:
    """日期标准化。fmt 可为预设名（iso/iso_datetime/cn）或包含 % 占位符的自定义格式。
    无法解析的值保持原样。"""
    _check_column(df, column)
    pattern = DATE_FORMATS.get(fmt, fmt)
    if "%" not in pattern:
        raise ValueError("日期格式无效，必须包含 % 占位符")
    original = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    formatted = parsed.dt.strftime(pattern)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), original)
    return result


def process_strings(df: pd.DataFrame, column: str, mode: str = "trim") -> pd.DataFrame:
    """字符串处理：大小写转换、空格处理、特殊字符过滤。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("不支持的字符串处理模式")

    def _process(v):
        if pd.isna(v):
            return v
        text = str(v)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "trim":
            return text.strip()
        if mode == "remove_space":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^0-9A-Za-z\u4e00-\u9fa5\s]", "", text)

    result = df.copy()
    result[column] = df[column].map(_process)
    return result


def apply_format_rules(df: pd.DataFrame, rules: List[dict]) -> pd.DataFrame:
    """依次应用格式化规则。字段不存在的规则会被跳过。"""
    result = df
    for rule in rules:
        column = rule.get("column")
        if column not in result.columns:
            continue
        kind = rule.get("type")
        if kind == "enum":
            result = replace_by_mapping(result, column, rule["mapping"])
        elif kind == "numeric":
            result = format_numeric(result, column, rule.get("mode", "decimal"),
                                    int(rule.get("decimals", 2)))
        elif kind == "date":
            result = standardize_dates(result, column, rule.get("fmt", "iso"))
        elif kind == "string":
            result = process_strings(result, column, rule.get("mode", "trim"))
        else:
            raise ValueError(f"未知的格式规则类型：{kind}")
    return result


# ---------------------------------------------------------------- 缺失值

def missing_statistics(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """缺失值统计。返回 (字段维度统计表, 记录维度统计表)。"""
    total = len(df)
    miss = df.isna().sum()
    ratio = miss.values / total if total else np.zeros(len(miss))
    field_df = pd.DataFrame({
        "字段名": list(df.columns),
        "缺失数": miss.values.astype(int),
        "缺失比例": ratio,
    })
    per_row = df.isna().sum(axis=1)
    dist = per_row.value_counts().sort_index()
    record_df = pd.DataFrame({
        "缺失字段数": dist.index.astype(int),
        "记录数": dist.values.astype(int),
    })
    record_df["记录占比"] = record_df["记录数"] / total if total else 0.0
    return field_df, record_df


def drop_missing_values(df: pd.DataFrame, column: str = None) -> pd.DataFrame:
    """删除缺失值记录。column 为空时删除任意字段缺失的记录，否则仅考虑指定字段。"""
    if column is None:
        return df.dropna().copy()
    _check_column(df, column)
    return df.dropna(subset=[column]).copy()


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """缺失值填充。method 可选：mean、median、mode、zero、ffill、bfill。返回填充后的 DataFrame。"""
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}，可选：{', '.join(FILL_METHODS)}")
    result = df.copy()
    series = df[column]
    if method in ("mean", "median", "zero"):
        num = analysis.numeric_series(series)
        if num is None:
            raise ValueError(f"字段 {column} 不是数值型字段，无法使用 {method} 方法填充")
        if method == "zero":
            result[column] = num.fillna(0)
        else:
            value = num.mean() if method == "mean" else num.median()
            if pd.isna(value):
                raise ValueError("该字段没有有效数值，无法计算填充值")
            result[column] = num.fillna(value)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有可用的众数")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    else:
        result[column] = series.bfill()
    return result


# ---------------------------------------------------------------- 异常值

def handle_outliers(df: pd.DataFrame, column: str, action: str = "mark",
                    method: str = "iqr", z_threshold: float = 3.0) -> pd.DataFrame:
    """异常值处理。
    action: mark（新增异常标记列）、replace（IQR 截断 / Z-score 以中位数替换）、
            remove（删除异常记录）、normalize（新增 Z-score 标准化列）。
    method: iqr 或 zscore。"""
    _check_column(df, column)
    num = analysis.numeric_series(df[column])
    if num is None:
        raise ValueError(f"字段 {column} 不是数值型字段，无法进行异常值处理")
    result = df.copy()
    if action == "normalize":
        result[f"{column}_Z分数"] = analysis.zscore_values(num)
        return result
    if method == "iqr":
        lower, upper = analysis.iqr_bounds(num)
        mask = (num < lower) | (num > upper)
    elif method == "zscore":
        if z_threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0")
        mask = analysis.zscore_outlier_mask(num, z_threshold)
    else:
        raise ValueError("异常检测方法只能是 iqr 或 zscore")
    mask = mask.fillna(False).astype(bool)
    if action == "mark":
        result[f"{column}_异常标记"] = mask
    elif action == "replace":
        if method == "iqr":
            result[column] = num.clip(lower, upper)
        else:
            result[column] = num.mask(mask, num.median())
    elif action == "remove":
        result = result.loc[~mask].copy()
    else:
        raise ValueError("异常值处理方式只能是 mark、replace、remove 或 normalize")
    return result

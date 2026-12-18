"""数据格式操作、缺失值处理、异常值处理与数据清洗模块。"""
import datetime
import os
import re
import warnings

import numpy as np
import pandas as pd

try:
    from .utils import AppError
except ImportError:  # 作为顶层模块导入时（src 目录位于 sys.path 中）
    try:
        from utils import AppError
    except ImportError:
        class AppError(ValueError):
            """可预期的业务错误。"""

try:
    from .analysis import iqr_bounds, to_numeric_series
except ImportError:  # 作为顶层模块导入时
    from analysis import iqr_bounds, to_numeric_series

DELIMITERS = [",", ";", "\t", " ", "，", "；"]
QUOTE_MODES = ("none", "single", "double")
NUMERIC_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "no_space", "filter_special")
ISO_FORMAT = "%Y-%m-%d"


def _check_columns(df: pd.DataFrame, columns) -> None:
    for col in columns:
        if col not in df.columns:
            raise AppError(f"字段不存在：{col}")


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df: pd.DataFrame, column, method: str) -> pd.DataFrame:
    """处理指定字段的缺失值。

    method 取值：
      - "drop"：删除该字段为缺失的记录
      - "mean" / "median"：均值 / 中位数填充（仅数值型）
      - "mode"：众数填充
      - "custom:<值>"：自定义值填充
    返回处理后的新 DataFrame（不修改原对象）。
    """
    _check_columns(df, [column])
    result = df.copy()
    series = result[column]
    method = str(method).strip()

    if method == "drop":
        return result.loc[series.notna()].reset_index(drop=True)

    if method.startswith("custom:"):
        raw_value = method[len("custom:"):]
        if raw_value == "":
            raise AppError("自定义填充值不能为空。")
        value = raw_value
        if pd.api.types.is_numeric_dtype(series):
            try:
                value = float(raw_value)
            except ValueError as exc:
                raise AppError(f"字段“{column}”为数值型，自定义填充值必须是数字。") from exc
        result[column] = series.fillna(value)
        return result

    if method in ("mean", "median"):
        if not pd.api.types.is_numeric_dtype(series):
            label = "均值" if method == "mean" else "中位数"
            raise AppError(f"字段“{column}”不是数值型，无法使用{label}填充。")
        fill = series.mean() if method == "mean" else series.median()
        if pd.isna(fill):
            raise AppError(f"字段“{column}”没有有效数值，无法计算填充值。")
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise AppError(f"字段“{column}”没有可用的众数。")
        fill = modes.iloc[0]
    else:
        raise AppError(f"不支持的缺失值处理方式：{method}")

    result[column] = series.fillna(fill)
    return result


def missing_by_field(df: pd.DataFrame) -> pd.DataFrame:
    """按字段统计缺失情况。"""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append({
            "字段名": str(col),
            "缺失数量": missing,
            "缺失比例(%)": round(missing / total * 100, 2) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "缺失数量", "缺失比例(%)"])


def missing_by_record(df: pd.DataFrame) -> dict:
    """按记录统计缺失情况。"""
    total = len(df)
    with_missing = int(df.isna().any(axis=1).sum())
    return {
        "记录总数": total,
        "含缺失值记录数": with_missing,
        "完整记录数": total - with_missing,
        "含缺失值记录比例(%)": round(with_missing / total * 100, 2) if total else 0.0,
    }


# ---------------------------------------------------------------------------
# 异常值处理与 Z-score
# ---------------------------------------------------------------------------

def compute_outlier_mask(series: pd.Series, method: str = "iqr", threshold=None) -> tuple:
    """计算异常值掩码与边界。method: iqr 或 zscore（zscore 需要阈值）。"""
    values = to_numeric_series(series, str(series.name))
    valid = values.dropna()
    if valid.empty:
        return pd.Series(False, index=values.index), (np.nan, np.nan)
    if method == "iqr":
        low, high = iqr_bounds(valid)
    elif method == "zscore":
        if threshold is None or threshold <= 0:
            raise AppError("Z-score 阈值必须为正数。")
        mean = float(valid.mean())
        std = float(valid.std(ddof=0))
        low, high = mean - threshold * std, mean + threshold * std
    else:
        raise AppError("异常值检测方法仅支持 iqr 或 zscore。")
    mask = values.notna() & ((values < low) | (values > high))
    return mask, (low, high)


def handle_outliers(df: pd.DataFrame, column, method: str = "iqr",
                    action: str = "mark", threshold=None) -> pd.DataFrame:
    """异常值处理。

    action：mark（新增标记列）、nan（替换为空值）、clip（截断到边界）、
            median（替换为中位数）、remove（删除异常记录）。
    """
    _check_columns(df, [column])
    if action not in ("mark", "nan", "clip", "median", "remove"):
        raise AppError("异常值处理方式不合法。")
    result = df.copy()
    mask, (low, high) = compute_outlier_mask(result[column], method, threshold)

    if action == "mark":
        result[f"{column}_异常标记"] = mask.to_numpy()
        return result
    if action == "remove":
        return result.loc[~mask.to_numpy()].reset_index(drop=True)

    numeric = to_numeric_series(result[column], str(column))
    if action == "nan":
        new_values = numeric.mask(mask)
    elif action == "clip":
        if pd.isna(low) or pd.isna(high):
            return result
        new_values = numeric.clip(lower=low, upper=high)
    else:  # median
        new_values = numeric.mask(mask, numeric.median())
    result[column] = new_values
    return result


def zscore_transform(df: pd.DataFrame, column, threshold=None) -> pd.DataFrame:
    """Z-score 标准化。新增 "<字段>_Z分数" 列；若给出阈值，另增 "<字段>_Z异常" 标记列。"""
    _check_columns(df, [column])
    if threshold is not None and threshold <= 0:
        raise AppError("Z-score 阈值必须为正数。")
    result = df.copy()
    series = to_numeric_series(df[column], str(column))
    mean = series.mean()
    std = series.std(ddof=0)
    if pd.isna(std) or std == 0:
        z = series * 0.0
    else:
        z = (series - mean) / std
    result[f"{column}_Z分数"] = z
    if threshold is not None:
        result[f"{column}_Z异常"] = (z.abs() > threshold).to_numpy()
    return result


# ---------------------------------------------------------------------------
# 数据格式操作
# ---------------------------------------------------------------------------

def normalize_mapping(mapping: dict) -> dict:
    """统一映射表键为去除空白的字符串。"""
    return {str(k).strip(): v for k, v in mapping.items()}


def load_mapping_file(path: str) -> dict:
    """读取枚举值映射文件（csv/xlsx/xls），第一列为原值，第二列为目标值。"""
    if not path or not os.path.isfile(path):
        raise AppError(f"映射文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        elif ext in (".xlsx", ".xls"):
            table = pd.read_excel(path, dtype=str)
        else:
            raise AppError("映射文件仅支持 csv、xlsx、xls 格式。")
    except AppError:
        raise
    except Exception as exc:
        raise AppError(f"读取映射文件失败：{exc}") from exc
    if table.shape[1] < 2:
        raise AppError("映射文件至少需要两列：原值、目标值。")
    mapping = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value)
    if not mapping:
        raise AppError("映射文件中没有有效的映射关系。")
    return mapping


def map_values(df: pd.DataFrame, column, mapping: dict, keep_unmapped: bool = True) -> pd.DataFrame:
    """枚举值替换。keep_unmapped 为 False 时，未匹配的值替换为空值。"""
    _check_columns(df, [column])
    if not mapping:
        raise AppError("映射表为空。")
    table = normalize_mapping(mapping)
    result = df.copy()

    def _convert(value):
        if pd.isna(value):
            return value
        candidates = [str(value).strip()]
        if isinstance(value, float) and value.is_integer():
            candidates.append(str(int(value)))
        for key in candidates:
            if key in table:
                return table[key]
        return value if keep_unmapped else np.nan

    result[column] = result[column].map(_convert)
    return result


def format_numeric_columns(df: pd.DataFrame, columns: list, mode: str = "decimal", decimals: int = 2) -> pd.DataFrame:
    """数值格式化：decimal（小数位）、percent（百分比字符串）、scientific（科学计数法字符串）。"""
    _check_columns(df, columns)
    if mode not in NUMERIC_MODES:
        raise AppError("数值格式类型不合法。")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 15:
        raise AppError("小数位数必须在 0 到 15 之间。")
    result = df.copy()
    for col in columns:
        series = to_numeric_series(result[col], str(col))
        if mode == "decimal":
            result[col] = series.round(decimals)
        elif mode == "percent":
            result[col] = series.map(
                lambda v: f"{v * 100:.{decimals}f}%" if pd.notna(v) else np.nan)
        else:
            result[col] = series.map(
                lambda v: f"{v:.{decimals}e}" if pd.notna(v) else np.nan)
    return result


def standardize_dates(df: pd.DataFrame, column, date_format: str = ISO_FORMAT) -> pd.DataFrame:
    """日期标准化。date_format 为 iso（ISO 8601，YYYY-MM-DD）或 strftime 格式字符串。
    无法解析的值保持原样。"""
    _check_columns(df, [column])
    fmt = ISO_FORMAT if str(date_format).lower() in ("iso", "iso8601") else str(date_format)
    try:
        datetime.datetime(2000, 1, 2, 3, 4, 5).strftime(fmt)
    except ValueError as exc:
        raise AppError(f"日期格式无效：{fmt}") from exc
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result[column] = formatted.where(parsed.notna(), result[column])
    return result


def _transform_text(text: str, mode: str) -> str:
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "strip":
        return text.strip()
    if mode == "no_space":
        return re.sub(r"\s+", "", text)
    if mode == "filter_special":
        return re.sub(r"[^\w\s]", "", text)
    raise AppError("字符串处理方式不合法。")


def process_strings(df: pd.DataFrame, columns: list, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、去空格、特殊字符过滤。"""
    _check_columns(df, columns)
    if mode not in STRING_MODES:
        raise AppError("字符串处理方式不合法。")
    result = df.copy()
    for col in columns:
        result[col] = result[col].map(
            lambda v: _transform_text(v, mode) if isinstance(v, str) else v)
    return result


def _wrap_text(text: str, quote: str, prefix: str, suffix: str) -> str:
    body = f"{prefix}{text}{suffix}"
    if quote == "single":
        return f"'{body}'"
    if quote == "double":
        return f'"{body}"'
    return body


def detect_delimiter(series: pd.Series):
    """自动识别字段中最常见的分隔符（逗号/分号/Tab/空格/中文逗号/中文分号）。"""
    counts = {d: 0 for d in DELIMITERS}
    for value in series.dropna().astype(str).head(500):
        for d in DELIMITERS:
            counts[d] += value.count(d)
    best = max(DELIMITERS, key=lambda d: counts[d])
    return best if counts[best] > 0 else None


def split_column_to_rows(df: pd.DataFrame, column, delimiter=None, quote: str = "none",
                         prefix: str = "", suffix: str = "", connector=None) -> pd.DataFrame:
    """列转行（行拆分模式）：按分隔符把单元格拆成多行。

    delimiter 为 None 时自动识别；quote 为文本标记方式（none/single/double）；
    prefix、suffix 为拆分项前后缀；connector 不为 None 时新增一列，
    将同一原始记录的拆分项用连接符合并。
    """
    _check_columns(df, [column])
    if quote not in QUOTE_MODES:
        raise AppError("文本标记方式不合法。")
    delim = delimiter if delimiter else detect_delimiter(df[column])
    merge_col = f"{column}_合并文本"
    columns = list(df.columns) + ([merge_col] if connector is not None else [])
    records = []
    for _, row in df.iterrows():
        raw = row[column]
        if pd.isna(raw):
            pieces = [np.nan]
        elif delim:
            pieces = [p.strip() for p in str(raw).split(delim)]
            pieces = [p for p in pieces if p] or [np.nan]
        else:
            text = str(raw).strip()
            pieces = [text] if text else [np.nan]
        values = [np.nan if pd.isna(p) else _wrap_text(str(p), quote, prefix, suffix)
                  for p in pieces]
        merged = None
        if connector is not None:
            merged = connector.join(v for v in values if isinstance(v, str))
        for value in values:
            record = dict(row)
            record[column] = value
            if connector is not None:
                record[merge_col] = merged
            records.append(record)
    return pd.DataFrame(records, columns=columns)


def row_to_column(df: pd.DataFrame, key_columns: list, value_column, connector: str = "_",
                  prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """行转列：按聚合关键字段分组，组内第 N 行的值转为新列。

    新列名为 "<前缀><值字段><连接符><序号><后缀>"。
    """
    if not key_columns:
        raise AppError("请至少选择一个聚合关键字段。")
    _check_columns(df, list(key_columns) + [value_column])
    if value_column in key_columns:
        raise AppError("值字段不能与聚合关键字段相同。")
    if df.empty:
        raise AppError("数据为空，无法进行行转列。")
    seq_col = "__序号__"
    temp = df[list(key_columns) + [value_column]].copy()
    temp[seq_col] = temp.groupby(list(key_columns), sort=False, dropna=False).cumcount() + 1
    wide = temp.set_index(list(key_columns) + [seq_col])[value_column].unstack(seq_col)
    wide.columns = [f"{prefix}{value_column}{connector}{int(c)}{suffix}" for c in wide.columns]
    return wide.reset_index()


def apply_format_rules(df: pd.DataFrame, rules: dict) -> pd.DataFrame:
    """按已配置的格式化规则处理数据（导出时使用）。

    规则键：numeric_columns、numeric_mode、decimals、date_columns、
            date_format、string_columns、string_mode。
    """
    result = df.copy()
    if not rules:
        return result
    numeric_cols = rules.get("numeric_columns") or []
    if numeric_cols:
        result = format_numeric_columns(
            result, numeric_cols, rules.get("numeric_mode", "decimal"), rules.get("decimals", 2))
    for col in rules.get("date_columns") or []:
        result = standardize_dates(result, col, rules.get("date_format", "iso"))
    string_cols = rules.get("string_columns") or []
    if string_cols:
        result = process_strings(result, string_cols, rules.get("string_mode", "strip"))
    return result

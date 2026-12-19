"""数据格式操作、内容清洗与格式规则应用模块。"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

try:
    from .analysis import classify_field_type, get_iqr_bounds, numeric_series, zscore_values
except ImportError:  # 作为顶层模块（src 位于搜索路径中）导入时
    from analysis import classify_field_type, get_iqr_bounds, numeric_series, zscore_values

TEXT_MARKS = {"none": ("", ""), "single": ("'", "'"), "double": ('"', '"')}
NUMERIC_MODES = ("fixed", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")
DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
FILL_METHODS = ("mean", "median", "mode")


def to_text(value: Any) -> str:
    """将单元格值转换为文本（整数值浮点数去除小数部分）。"""
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _require_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _require_columns(df: pd.DataFrame, columns: Sequence[str]) -> None:
    for column in columns:
        _require_column(df, column)


def _unique_output_name(df: pd.DataFrame, base: str) -> str:
    name = base
    idx = 2
    while name in df.columns:
        name = f"{base}_{idx}"
        idx += 1
    return name


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def parse_mapping(text: str) -> Dict[str, str]:
    """解析枚举映射文本（格式 原值=新值，多个以逗号或分号分隔）。"""
    mapping: Dict[str, str] = {}
    for item in re.split(r"[,;，；]", text):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValueError(f"映射项格式错误（应为 原值=新值）：{item}")
        key, value = item.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError("映射的原值不能为空。")
        if key in mapping:
            raise ValueError(f"映射原值重复：{key}")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("映射规则不能为空，请按 原值=新值 的格式输入。")
    return mapping


def transform_row_to_column(
    df: pd.DataFrame,
    key_column: str,
    value_column: str,
    delimiter: str = ",",
    connector: str = "",
    prefix: str = "",
    suffix: str = "",
) -> pd.DataFrame:
    """行转列：按关键字段聚合，将值字段合并为一个字符串。

    每个值形式为 prefix + 值 + suffix；值之间的分隔符为 connector + delimiter。
    """
    _require_columns(df, [key_column, value_column])
    if key_column == value_column:
        raise ValueError("关键字段与值字段不能相同。")
    separator = f"{connector}{delimiter}"
    rows = []
    for key, group in df.groupby(key_column, sort=False):
        values = [f"{prefix}{to_text(v)}{suffix}" for v in group[value_column].dropna()]
        rows.append({key_column: key, value_column: separator.join(values)})
    return pd.DataFrame(rows, columns=[key_column, value_column])


def transform_column_to_row(
    df: pd.DataFrame,
    columns: Sequence[str],
    connector: str = "",
    prefix: str = "",
    suffix: str = "",
    text_mark: str = "none",
    output_column: str = "合并结果",
) -> pd.DataFrame:
    """列转行（逐行模式）：将每行所选字段合并为一个字符串，固定使用逗号作为分隔符。

    text_mark 可选 none（不加标记）、single（单引号）、double（双引号）。
    结果追加在原数据右侧。
    """
    if not columns:
        raise ValueError("请至少选择一个字段。")
    _require_columns(df, columns)
    if text_mark not in TEXT_MARKS:
        raise ValueError("文本标记方式无效。")
    left, right = TEXT_MARKS[text_mark]
    separator = f"{connector},"
    merged = []
    for _, row in df[list(columns)].iterrows():
        items = [
            f"{left}{prefix}{to_text(v)}{suffix}{right}"
            for v in row.tolist()
            if not pd.isna(v)
        ]
        merged.append(separator.join(items))
    result = df.copy()
    result[_unique_output_name(result, output_column)] = merged
    return result


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """枚举值替换：根据映射字典替换字段中的值。"""
    _require_column(df, column)
    out = df.copy()

    def _replace(value: Any) -> Any:
        if pd.isna(value):
            return value
        return mapping.get(to_text(value), value)

    out[column] = df[column].map(_replace)
    return out


def format_numeric(df: pd.DataFrame, column: str, decimals: int = 2, mode: str = "fixed") -> pd.DataFrame:
    """数值格式化：fixed（小数位）、percent（百分比字符串）、scientific（科学计数法字符串）。"""
    if mode not in NUMERIC_MODES:
        raise ValueError("数值格式化方式无效。")
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为非负整数。")
    series = numeric_series(df, column)
    out = df.copy()
    if mode == "fixed":
        out[column] = series.round(decimals)
    elif mode == "percent":
        out[column] = series.map(
            lambda v: "" if pd.isna(v) else f"{v * 100:.{decimals}f}%"
        )
    else:
        out[column] = series.map(
            lambda v: "" if pd.isna(v) else f"{v:.{decimals}e}"
        )
    return out


def standardize_dates(df: pd.DataFrame, column: str, fmt: str = "date") -> pd.DataFrame:
    """日期标准化为 ISO 8601：date（YYYY-MM-DD）或 datetime（YYYY-MM-DDTHH:MM:SS）。无法解析的值置为空。"""
    _require_column(df, column)
    if fmt not in DATE_FORMATS:
        raise ValueError("日期格式仅支持 ISO 8601：date 或 datetime。")
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    formatted = parsed.dt.strftime(DATE_FORMATS[fmt])
    out = df.copy()
    out[column] = formatted.where(parsed.notna(), None)
    return out


def process_strings(df: pd.DataFrame, column: str, mode: str = "trim") -> pd.DataFrame:
    """字符串处理：upper、lower、title、trim（去首尾空格）、remove_spaces（去所有空格）、filter_special（过滤特殊字符）。"""
    _require_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式无效。")

    def _process(value: Any) -> Any:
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
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^\w\s]", "", text)

    out = df.copy()
    out[column] = df[column].map(_process)
    return out


def apply_format_rules(df: pd.DataFrame, rules: Sequence[Dict[str, Any]]) -> pd.DataFrame:
    """依次应用格式规则。规则字典包括：
    {"type": "enum", "column", "mapping"}
    {"type": "numeric", "column", "decimals", "mode"}
    {"type": "date", "column", "fmt"}
    {"type": "string", "column", "mode"}
    字段不存在的规则会被跳过。
    """
    out = df.copy()
    for rule in rules:
        kind = rule.get("type")
        column = rule.get("column")
        if column is not None and column not in out.columns:
            continue
        if kind == "enum":
            out = replace_enum_values(out, column, rule["mapping"])
        elif kind == "numeric":
            out = format_numeric(out, column, int(rule.get("decimals", 2)), rule.get("mode", "fixed"))
        elif kind == "date":
            out = standardize_dates(out, column, rule.get("fmt", "date"))
        elif kind == "string":
            out = process_strings(out, column, rule.get("mode", "trim"))
        else:
            raise ValueError(f"未知的格式规则类型：{kind}")
    return out


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def missing_stats_by_record(df: pd.DataFrame) -> dict:
    """按记录维度统计缺失情况。"""
    total = int(len(df))
    missing_per_row = df.isna().sum(axis=1)
    rows_with_missing = int((missing_per_row > 0).sum())
    distribution = {
        int(k): int(v) for k, v in missing_per_row.value_counts().sort_index().items()
    }
    return {
        "total_records": total,
        "records_with_missing": rows_with_missing,
        "complete_records": total - rows_with_missing,
        "missing_ratio": (rows_with_missing / total) if total else 0.0,
        "missing_count_distribution": distribution,
    }


def drop_missing_values(df: pd.DataFrame, columns: Optional[Sequence[str]] = None) -> pd.DataFrame:
    """删除含缺失值的记录。columns 为 None 时检查全部字段。"""
    if columns:
        _require_columns(df, columns)
        result = df.dropna(subset=list(columns))
    else:
        result = df.dropna()
    return result.reset_index(drop=True)


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """缺失值填充，返回填充后的 DataFrame。

    method 取值：
      "mean"        均值填充（仅数值字段）
      "median"      中位数填充（仅数值字段）
      "mode"        众数填充（取非缺失值中出现次数最多的值，次数相同取先出现者）
      "custom:值"   自定义数值填充（仅数值字段，如 "custom:0"）
    """
    _require_column(df, column)
    raw_method = str(method).strip()
    normalized = raw_method.lower()

    if normalized == "mode":
        non_null = [v for v in df[column].tolist() if not pd.isna(v)]
        if not non_null:
            raise ValueError(f"字段“{column}”没有可用于计算众数的有效值。")
        counts: Dict[Any, int] = {}
        for v in non_null:
            counts[v] = counts.get(v, 0) + 1
        best = None
        best_count = -1
        for v, c in counts.items():
            if c > best_count:
                best, best_count = v, c
        result = df.copy()
        result[column] = df[column].fillna(best)
        return result

    if classify_field_type(df[column]) != "numerical":
        raise ValueError(f"缺失值填充仅适用于数值字段，“{column}”不是数值字段。")
    series = numeric_series(df, column)

    if normalized == "mean":
        value = series.mean()
    elif normalized == "median":
        value = series.median()
    elif normalized.startswith("custom:"):
        text = raw_method[len("custom:"):].strip()
        try:
            value = float(text)
        except ValueError as exc:
            raise ValueError("自定义填充值必须为数值。") from exc
        if not np.isfinite(value):
            raise ValueError("自定义填充值必须为有限的数值。")
    else:
        raise ValueError(f"不支持的填充方式：{method}")

    if pd.isna(value):
        raise ValueError(f"字段“{column}”没有可用于计算的有效数值。")

    result = df.copy()
    result[column] = series.fillna(float(value))
    return result


# ---------------------------------------------------------------------------
# 异常值处理
# ---------------------------------------------------------------------------

def mark_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """基于 IQR 标记异常值，新增布尔列“{字段}_异常标记”。"""
    series = numeric_series(df, column)
    low, high = get_iqr_bounds(series)
    out = df.copy()
    out[f"{column}_异常标记"] = ((series < low) | (series > high)).to_numpy()
    return out


def replace_outliers_iqr(df: pd.DataFrame, column: str, strategy: str = "clip") -> pd.DataFrame:
    """基于 IQR 替换异常值。strategy: clip（替换为 IQR 边界值）或 median（替换为中位数）。"""
    series = numeric_series(df, column)
    low, high = get_iqr_bounds(series)
    mask = (series < low) | (series > high)
    out = df.copy()
    if strategy == "clip":
        out[column] = series.clip(lower=low, upper=high)
    elif strategy == "median":
        out[column] = series.mask(mask, series.median())
    else:
        raise ValueError("异常值替换方式仅支持 clip 或 median。")
    return out


def zscore_transform(df: pd.DataFrame, column: str, threshold: float) -> pd.DataFrame:
    """Z-score 标准化，新增“{字段}_Z分数”列，并以阈值标记“{字段}_Z异常”（|z| > threshold）。"""
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score 阈值必须为大于 0 的数值。")
    series = numeric_series(df, column)
    z = zscore_values(series)
    out = df.copy()
    out[f"{column}_Z分数"] = z.to_numpy()
    out[f"{column}_Z异常"] = (z.abs() > threshold).to_numpy()
    return out

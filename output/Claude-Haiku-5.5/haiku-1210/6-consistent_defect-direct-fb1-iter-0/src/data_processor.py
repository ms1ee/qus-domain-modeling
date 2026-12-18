"""数据内容清洗模块：缺失值统计、删除与填充，Z-score转换，异常值检测与处理。"""

import math
import numbers

import numpy as np
import pandas as pd

try:
    from src.analysis import ensure_column, ensure_numeric, iqr_bounds, iqr_outlier_mask, numeric_values
except ImportError:  # 当 src/ 目录被直接加入 sys.path 时使用顶层模块导入
    from analysis import ensure_column, ensure_numeric, iqr_bounds, iqr_outlier_mask, numeric_values

OUTLIER_ACTIONS = ("mark", "remove", "clip", "median", "mean", "nan")

_METHOD_ALIASES = {
    "mean": "mean", "avg": "mean", "average": "mean", "均值": "mean", "平均值": "mean",
    "median": "median", "中位数": "median",
    "mode": "mode", "众数": "mode",
    "delete": "delete", "drop": "delete", "删除": "delete",
}


def _normalize_method(method):
    """规范化填充方式，返回 (方式名称, 自定义数值或 None)。

    - 数值类型（非布尔）视为自定义填充值；
    - 字符串 custom:<数值> / custom=<数值> 视为自定义填充值；
    - 可解析为数字且不是已知方式名的字符串同样视为自定义填充值。
    """
    if isinstance(method, numbers.Number) and not isinstance(method, bool):
        value = float(method)
        if not math.isfinite(value):
            raise ValueError("自定义填充值必须是有限的数字。")
        return "custom", value

    text = str(method).strip()
    lowered = text.lower()
    for prefix in ("custom:", "custom=", "custom"):
        if lowered.startswith(prefix):
            raw = text[len(prefix):].strip()
            try:
                value = float(raw)
            except ValueError as exc:
                raise ValueError("自定义填充值必须是数字。") from exc
            if not math.isfinite(value):
                raise ValueError("自定义填充值必须是有限的数字。")
            return "custom", value

    if lowered in _METHOD_ALIASES:
        return _METHOD_ALIASES[lowered], None
    if text in _METHOD_ALIASES:
        return _METHOD_ALIASES[text], None

    try:
        value = float(text)
    except ValueError:
        return lowered, None
    if math.isfinite(value):
        return "custom", value
    return lowered, None


# ---------------- 缺失值处理 ----------------

def handle_missing_values_fill(df, column, method):
    """对单个字段进行缺失值处理，返回处理后的 DataFrame。

    method 取值（不区分大小写）：
      - "mean"：均值填充（数值字段）
      - "median"：中位数填充（数值字段）
      - "mode"：众数填充（数值字段，并列时取最小值）
      - "custom:<数值>"、"custom=<数值>"，或直接传入数值（如 0、"0"）：自定义值填充（数值字段）
      - "delete"：删除该字段为缺失的记录
    """
    ensure_column(df, column)
    method_key, custom_value = _normalize_method(method)
    out = df.copy()

    if method_key == "delete":
        return out.dropna(subset=[column]).reset_index(drop=True)

    ensure_numeric(df, column)
    values = pd.to_numeric(out[column], errors="coerce").astype(float)

    if method_key == "custom":
        fill = custom_value
    elif method_key == "mean":
        fill = values.mean()
    elif method_key == "median":
        fill = values.median()
    elif method_key == "mode":
        modes = values.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有有效数值，无法计算众数。")
        fill = float(modes.min())
    else:
        raise ValueError(f"不支持的填充方式：{method}")

    if fill is None or pd.isna(fill):
        raise ValueError("该字段没有有效数值，无法计算填充值。")
    out[column] = values.fillna(float(fill))
    return out


def missing_record_statistics(df) -> dict:
    """按记录维度统计缺失情况。"""
    total = len(df)
    missing_per_row = df.isna().sum(axis=1)
    with_missing = int((missing_per_row > 0).sum())
    distribution = {int(k): int(v)
                    for k, v in missing_per_row.value_counts().sort_index().items()}
    return {
        "total_records": total,
        "records_with_missing": with_missing,
        "complete_records": total - with_missing,
        "missing_record_rate": with_missing / total if total else 0.0,
        "missing_count_distribution": distribution,
    }


def delete_missing_records(df, subset=None):
    """删除含缺失值的记录，subset 为 None 时考虑全部字段。返回 (新DataFrame, 删除条数)。"""
    if subset:
        for col in subset:
            ensure_column(df, col)
    out = df.dropna(subset=subset if subset else None).reset_index(drop=True)
    return out, len(df) - len(out)


# ---------------- Z-score ----------------

def _validate_threshold(threshold):
    if threshold is None or not isinstance(threshold, (int, float)) or threshold <= 0:
        raise ValueError("阈值必须为大于0的数字。")


def zscore_series(df, column) -> pd.Series:
    """计算数值字段的 Z-score 标准化值（总体标准差），缺失值保持为缺失。"""
    ensure_numeric(df, column)
    values = pd.to_numeric(df[column], errors="coerce").astype(float)
    mean = values.mean()
    std = values.std(ddof=0)
    if pd.isna(std) or std == 0:
        z = pd.Series(0.0, index=values.index)
    else:
        z = (values - mean) / std
    return z.where(values.notna())


def zscore_outlier_mask(df, column, threshold) -> pd.Series:
    """Z-score 绝对值超过阈值的异常值掩码。"""
    _validate_threshold(threshold)
    z = zscore_series(df, column)
    return (z.abs() > threshold).fillna(False).astype(bool)


def add_zscore(df, column, threshold=None) -> pd.DataFrame:
    """新增 Z-score 转换列 {column}_zscore；若给定阈值，同时新增 {column}_zscore_outlier 标记列。"""
    out = df.copy()
    out[f"{column}_zscore"] = zscore_series(df, column)
    if threshold is not None:
        _validate_threshold(threshold)
        out[f"{column}_zscore_outlier"] = zscore_outlier_mask(df, column, threshold)
    return out


# ---------------- 异常值处理 ----------------

def _bounds(df, column, detect, threshold):
    if detect == "iqr":
        return iqr_bounds(df[column])
    values = numeric_values(df[column])
    mean = values.mean()
    std = values.std(ddof=0)
    return float(mean - threshold * std), float(mean + threshold * std)


def process_outliers(df, column, detect="iqr", action="mark", threshold=None):
    """异常值处理。

    detect: "iqr" 或 "zscore"（zscore 需要 threshold）
    action: mark（标记为 {column}_outlier）/ remove（删除）/ clip（截断到边界）/
            median（替换为中位数）/ mean（替换为均值）/ nan（替换为空值）
    返回 (处理后的 DataFrame, 检测到的异常值数量)。
    """
    ensure_numeric(df, column)
    if detect == "iqr":
        mask = iqr_outlier_mask(df, column)
    elif detect == "zscore":
        _validate_threshold(threshold)
        mask = zscore_outlier_mask(df, column, threshold)
    else:
        raise ValueError("异常值检测方法仅支持 iqr 或 zscore。")
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}")

    count = int(mask.sum())
    out = df.copy()
    values = pd.to_numeric(out[column], errors="coerce").astype(float)

    if action == "mark":
        out[f"{column}_outlier"] = mask
        return out, count
    if action == "remove":
        return out.loc[~mask].reset_index(drop=True), count
    if action == "clip":
        lower, upper = _bounds(df, column, detect, threshold)
        out[column] = values.clip(lower, upper)
        return out, count
    if action == "median":
        fill = values.median()
    elif action == "mean":
        fill = values.mean()
    else:
        fill = np.nan
    out[column] = values.mask(mask, fill)
    return out, count

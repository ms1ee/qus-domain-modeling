"""数据内容清洗：缺失值统计/删除/填充，异常值处理，Z-score 标准化。"""
import numpy as np
import pandas as pd

from src.analysis._common import is_numeric_column
from src.analysis.outliers import iqr_bounds, outlier_mask
from src.data_processor._utils import ensure_columns, ensure_numeric_columns

FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero")
OUTLIER_ACTIONS = ("mark", "remove", "cap", "missing", "median")


def missing_value_stats(df):
    """缺失值统计：按字段和按记录两个维度。"""
    total_rows = len(df)
    missing = df.isna()
    field_summary = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": missing.sum().values.astype(int),
    })
    field_summary["缺失比例(%)"] = (
        (field_summary["缺失数"] / total_rows * 100).round(2) if total_rows else 0.0
    )

    per_row = missing.sum(axis=1)
    distribution = per_row.value_counts().sort_index()
    record_summary = pd.DataFrame({
        "缺失字段数": distribution.index.astype(int),
        "记录数": distribution.values.astype(int),
    })
    return {
        "field_summary": field_summary,
        "record_summary": record_summary,
        "total_rows": total_rows,
        "total_missing": int(missing.values.sum()),
        "records_with_missing": int((per_row > 0).sum()),
    }


def drop_missing_values(df, how="any", subset=None):
    """删除缺失值所在记录。how: any（任一缺失即删除）/ all（全部缺失才删除）。"""
    if how not in ("any", "all"):
        raise ValueError("删除规则仅支持 any 或 all。")
    cols = ensure_columns(df, subset) if subset else None
    return df.dropna(how=how, subset=cols).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """缺失值填充。

    method: mean（均值）、median（中位数）、mode（众数）、
            ffill（前向填充）、bfill（后向填充）、zero（填充为 0）。
    返回填充后的新 DataFrame。
    """
    ensure_columns(df, [column])
    if not isinstance(method, str):
        raise ValueError("填充方法必须为字符串。")
    key = method.strip().lower()
    if key not in FILL_METHODS:
        raise ValueError("填充方法仅支持：mean、median、mode、ffill、bfill、zero。")

    out = df.copy()
    series = out[column]
    if key in ("mean", "median"):
        if not is_numeric_column(series):
            raise ValueError(f"字段 {column} 不是数值类型，无法使用 {key} 填充。")
        fill_value = series.mean() if key == "mean" else series.median()
        if pd.isna(fill_value):
            return out
        out[column] = series.fillna(fill_value)
    elif key == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            return out
        out[column] = series.fillna(modes.iloc[0])
    elif key == "ffill":
        out[column] = series.ffill()
    elif key == "bfill":
        out[column] = series.bfill()
    else:
        out[column] = series.fillna(0)
    return out


def zscore_normalize(df, column, output_column=None):
    """Z-score 标准化，结果存入新字段（默认 <字段>_zscore），原字段保留。"""
    ensure_numeric_columns(df, [column])
    series = df[column].astype(float)
    mean = series.mean()
    std = series.std(ddof=0)
    name = output_column or f"{column}_zscore"
    out = df.copy()
    if pd.isna(std) or std == 0:
        out[name] = np.where(series.isna(), np.nan, 0.0)
    else:
        out[name] = (series - mean) / std
    return out


def handle_outliers(df, column, action="mark"):
    """IQR 异常值处理。

    action: mark（新增异常标记列）/ remove（删除异常行）/ cap（截断至上下界）/
            missing（替换为缺失值）/ median（替换为中位数）。
    """
    ensure_numeric_columns(df, [column])
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式无效。")
    mask = outlier_mask(df, column)
    _, _, lower, upper = iqr_bounds(df[column])
    out = df.copy()
    if action == "mark":
        out[f"{column}_异常标记"] = mask
    elif action == "remove":
        out = out[~mask].reset_index(drop=True)
    elif action == "cap":
        out[column] = out[column].astype(float).clip(lower=lower, upper=upper)
    elif action == "missing":
        out[column] = out[column].astype(float)
        out.loc[mask, column] = np.nan
    else:
        out[column] = out[column].astype(float)
        out.loc[mask, column] = float(df[column].median())
    return out

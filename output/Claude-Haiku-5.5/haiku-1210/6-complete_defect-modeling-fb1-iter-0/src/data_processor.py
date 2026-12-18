"""数据内容清洗模块：缺失值处理、异常值处理与 Z-score 标准化。"""

from __future__ import annotations

import numpy as np
import pandas as pd

from analysis import compute_iqr_bounds, is_numeric_series

OUTLIER_HANDLING_MODES = {
    "mark": "标记异常值",
    "clip": "替换为边界值",
    "median": "替换为中位数",
    "remove": "删除异常行",
}


def _require_column(df, column) -> None:
    if not isinstance(df, pd.DataFrame):
        raise TypeError("数据必须为 pandas.DataFrame 类型。")
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def missing_statistics(df: pd.DataFrame) -> dict:
    """按字段和按记录统计缺失情况。"""
    if not isinstance(df, pd.DataFrame):
        raise TypeError("数据必须为 pandas.DataFrame 类型。")
    total_rows, total_cols = df.shape
    per_field = df.isna().sum()
    per_row = df.isna().sum(axis=1)

    field_ratio = per_field.values / total_rows if total_rows else np.zeros(total_cols)
    row_ratio = per_row.values / total_cols if total_cols else np.zeros(total_rows)

    by_field = pd.DataFrame({
        "字段": [str(c) for c in df.columns],
        "缺失数": per_field.values.astype(int),
        "缺失比例": field_ratio.astype(float),
    })
    by_record = pd.DataFrame({
        "行号": list(range(1, total_rows + 1)),
        "缺失数": per_row.values.astype(int),
        "缺失比例": row_ratio.astype(float),
    })
    total_ratio = float(df.isna().values.mean()) if df.size else 0.0
    return {
        "by_field": by_field,
        "by_record": by_record,
        "total_missing_ratio": total_ratio,
        "rows_with_missing": int((per_row.values > 0).sum()),
    }


def delete_missing_values(df: pd.DataFrame, columns=None, how: str = "any") -> pd.DataFrame:
    """删除含缺失值的记录。columns 为 None 时检查全部字段。"""
    if how not in ("any", "all"):
        raise ValueError("删除方式仅支持 any 或 all。")
    if columns is not None:
        for c in columns:
            _require_column(df, c)
        columns = list(columns)
    return df.dropna(subset=columns, how=how).reset_index(drop=True)


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """对指定字段的缺失值进行填充，返回填充后的新 DataFrame。

    method 取值：
      "mean" 均值、"median" 中位数、"mode" 众数、"zero" 填充 0、
      "ffill" 前向填充、"bfill" 后向填充、"constant:<值>" 指定常量。
    """
    _require_column(df, column)
    raw = str(method).strip() if method is not None else ""
    key = raw.lower()
    series = df[column]
    result = df.copy()

    if key.startswith("constant:"):
        value = raw.split(":", 1)[1]
        if is_numeric_series(series):
            try:
                value = float(value)
            except ValueError as exc:
                raise ValueError("数值字段的填充常量必须为数字。") from exc
        result[column] = series.fillna(value)
        return result

    if key in ("mean", "median", "zero"):
        if not is_numeric_series(series):
            raise ValueError("均值、中位数和 0 填充仅适用于数值字段。")
        if key == "mean":
            value = series.mean()
        elif key == "median":
            value = series.median()
        else:
            value = 0.0
        if pd.isna(value):
            raise ValueError("该字段没有可用于计算的有效数值。")
        result[column] = series.fillna(value)
    elif key == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用的众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif key == "ffill":
        result[column] = series.ffill()
    elif key == "bfill":
        result[column] = series.bfill()
    else:
        raise ValueError(f"不支持的填充方式：{method}")
    return result


def zscore_normalize(df: pd.DataFrame, column: str, new_column: str | None = None):
    """Z-score 标准化，新增一列保存结果。返回 (新数据, {mean, standardDeviation})。"""
    _require_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError("Z-score 标准化只适用于数值字段。")
    series = pd.to_numeric(df[column], errors="coerce")
    mean = float(series.mean())
    std = float(series.std(ddof=0))
    if pd.isna(mean) or pd.isna(std) or std == 0:
        raise ValueError("标准差为 0 或无有效数据，无法进行 Z-score 标准化。")
    result = df.copy()
    name = new_column or f"{column}_zscore"
    result[name] = (series - mean) / std
    return result, {"mean": mean, "standardDeviation": std}


def outlier_mask(df: pd.DataFrame, column: str, lower=None, upper=None):
    """返回 (异常值布尔序列, 下界, 上界)。未指定边界时使用 IQR 边界。"""
    _require_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError("异常值处理只适用于数值字段。")
    if lower is None or upper is None:
        _, _, lo, up = compute_iqr_bounds(df[column])
        lower = lo if lower is None else lower
        upper = up if upper is None else upper
    series = df[column]
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    return mask, float(lower), float(upper)


def handle_outliers(df: pd.DataFrame, column: str, handling_mode: str,
                    lower=None, upper=None) -> pd.DataFrame:
    """异常值处理：mark 标记 / clip 替换为边界 / median 替换为中位数 / remove 删除。"""
    if handling_mode not in OUTLIER_HANDLING_MODES:
        raise ValueError("不支持的异常值处理方式。")
    mask, lower, upper = outlier_mask(df, column, lower, upper)
    result = df.copy()
    if handling_mode == "mark":
        result[f"{column}_是否异常"] = mask.values
    elif handling_mode == "clip":
        result[column] = pd.to_numeric(result[column], errors="coerce").clip(lower, upper)
    elif handling_mode == "median":
        normal_values = pd.to_numeric(result.loc[~mask, column], errors="coerce")
        median = normal_values.median()
        if pd.isna(median):
            raise ValueError("没有非异常值可用于计算中位数。")
        result.loc[mask, column] = median
    else:
        result = result.loc[~mask].reset_index(drop=True)
    return result

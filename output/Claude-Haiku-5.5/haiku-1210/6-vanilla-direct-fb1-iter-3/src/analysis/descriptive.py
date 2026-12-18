"""描述性统计。"""
import pandas as pd
from pandas.api.types import is_numeric_dtype


def _py(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    return value.item() if hasattr(value, "item") else value


def get_descriptive_stats(df: pd.DataFrame, column) -> dict:
    """计算字段描述性统计。

    数值型返回：mean, median, std, range, quartiles({"25%", "75%"})。
    分类型返回：counts, frequencies, mode, unique_count。
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    full = df[column]
    series = full.dropna()
    if series.empty:
        raise ValueError(f"字段 {column} 没有有效数据")

    if is_numeric_dtype(full):
        values = series.astype(float)
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }

    counts_series = series.value_counts()
    total = int(counts_series.sum())
    counts = {_py(k): int(v) for k, v in counts_series.items()}
    frequencies = {_py(k): float(v) / total for k, v in counts_series.items()}
    mode = _py(counts_series.index[0])
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(series.nunique()),
    }

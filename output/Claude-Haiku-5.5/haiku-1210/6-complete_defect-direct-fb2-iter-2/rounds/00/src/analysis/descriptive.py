"""描述性统计。"""
import pandas as pd

from src.analysis._common import ensure_column, is_numeric_column


def _native(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    try:
        return value.item()
    except (AttributeError, ValueError):
        return value


def get_descriptive_stats(df, column):
    """计算单个字段的描述性统计。

    数值字段返回键：mean, median, std, range, quartiles（含 "25%"、"75%"）。
    分类字段返回键：counts, frequencies, mode, unique_count。
    """
    ensure_column(df, column)
    series = df[column]
    clean = series.dropna()
    if clean.empty:
        raise ValueError(f"字段 {column} 没有有效数据。")

    if is_numeric_column(series):
        return {
            "mean": float(clean.mean()),
            "median": float(clean.median()),
            "std": float(clean.std()),
            "range": float(clean.max() - clean.min()),
            "quartiles": {
                "25%": float(clean.quantile(0.25)),
                "75%": float(clean.quantile(0.75)),
            },
        }

    counts = clean.value_counts(sort=True)
    total = int(counts.sum())
    counts_dict = {_native(k): int(v) for k, v in counts.items()}
    frequencies = {_native(k): (int(v) / total if total else 0.0) for k, v in counts.items()}
    mode = _native(counts.index[0])
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(clean.nunique()),
    }


def describe_all(df):
    """对所有字段生成统计概览表（DataFrame）。"""
    rows = []
    for col in df.columns:
        series = df[col]
        valid = int(series.notna().sum())
        row = {
            "字段": str(col),
            "有效值数": valid,
            "唯一值数": int(series.nunique(dropna=True)),
        }
        if valid > 0:
            stats = get_descriptive_stats(df, col)
            if is_numeric_column(series):
                row.update({
                    "均值": stats["mean"],
                    "中位数": stats["median"],
                    "标准差": stats["std"],
                    "极差": stats["range"],
                    "25%分位数": stats["quartiles"]["25%"],
                    "75%分位数": stats["quartiles"]["75%"],
                })
            else:
                row["众数"] = stats["mode"]
        rows.append(row)
    return pd.DataFrame(rows)

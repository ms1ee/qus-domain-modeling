"""Statistical analysis: outliers, descriptive statistics, distributions, correlation and missing values."""
import pandas as pd

from excel_io import as_numeric, classify_field, safe_ratio

VALID_CORRELATION_METHODS = ("pearson", "spearman")
VALID_BINNING_METHODS = ("equalWidth", "equalFrequency")


def check_column(df: pd.DataFrame, column) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def to_numeric_series(df: pd.DataFrame, column) -> pd.Series:
    """Return the column as floats; raise if the field is not numerical."""
    check_column(df, column)
    series = df[column]
    if classify_field(series) != "numerical":
        raise ValueError(f"字段 '{column}' 不是数值字段，无法进行该操作。")
    return as_numeric(series)


def compute_iqr_bounds(values, multiplier: float = 1.5):
    """Return (lower_bound, upper_bound) using the interquartile range rule."""
    series = pd.Series(values, dtype="float64").dropna()
    if series.empty:
        raise ValueError("数据为空，无法计算四分位数。")
    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    return q1 - multiplier * iqr, q3 + multiplier * iqr


def _iqr_mask(df: pd.DataFrame, column, multiplier: float = 1.5):
    values = to_numeric_series(df, column)
    lower, upper = compute_iqr_bounds(values, multiplier)
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    return mask, lower, upper


def detect_outliers_iqr(df: pd.DataFrame, column) -> pd.DataFrame:
    """Return the rows of df whose value in column lies outside the IQR bounds."""
    mask, _, _ = _iqr_mask(df, column)
    return df.loc[mask].copy()


def get_iqr_summary(df: pd.DataFrame, column, multiplier: float = 1.5) -> dict:
    mask, lower, upper = _iqr_mask(df, column, multiplier)
    return {
        "method": "IQR",
        "lowerBound": lower,
        "upperBound": upper,
        "outlierCount": int(mask.sum()),
    }


def get_descriptive_stats(df: pd.DataFrame, column) -> dict:
    """Descriptive statistics.

    Numerical column: keys "mean", "median", "std" (sample std, ddof=1), "range",
    "quartiles" (dict with keys "25%" and "75%").
    Categorical column: keys "counts" (value -> count), "frequencies" (value -> ratio),
    "mode" (single most frequent value as a string; ties resolved by sorted order),
    "unique_count" (number of distinct non-missing values).
    """
    check_column(df, column)
    if classify_field(df[column]) == "numerical":
        values = as_numeric(df[column]).dropna()
        if values.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值。")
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

    values = df[column].dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有有效数据。")
    counts_series = values.value_counts()
    total = int(counts_series.sum())
    counts = {str(k): int(v) for k, v in counts_series.items()}
    frequencies = {str(k): float(v) / total for k, v in counts_series.items()}
    modes = values.mode().tolist()
    mode_value = str(modes[0]) if modes else ""
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode_value,
        "unique_count": int(values.nunique()),
    }


def get_frequency_distribution(df: pd.DataFrame, column, method: str = "equalWidth",
                               bin_count: int = 10) -> pd.DataFrame:
    """Frequency distribution table using equal-width or equal-frequency binning."""
    if method not in VALID_BINNING_METHODS:
        raise ValueError("分箱方法无效，应为 equalWidth 或 equalFrequency。")
    if not 2 <= int(bin_count) <= 100:
        raise ValueError("分箱数量应在 2 到 100 之间。")
    values = to_numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")
    if method == "equalWidth":
        categories = pd.cut(values, bins=int(bin_count), include_lowest=True)
    else:
        categories = pd.qcut(values, q=int(bin_count), duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": counts.values.astype(int),
    })
    table["频率"] = table["频数"] / total if total else 0.0
    table["累计频率"] = table["频率"].cumsum()
    return table


def compute_zscores(df: pd.DataFrame, column):
    """Return (z_scores, mean, std) using the sample standard deviation."""
    values = to_numeric_series(df, column)
    mean = float(values.mean())
    std = float(values.std(ddof=1))
    if pd.isna(std) or std == 0:
        raise ValueError(f"字段 '{column}' 的标准差为0或数据不足，无法进行Z-score标准化。")
    return (values - mean) / std, mean, std


def compute_missing_statistics(df: pd.DataFrame) -> dict:
    """Missing value statistics by field and by record."""
    total_rows = len(df)
    field_rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        field_rows.append({
            "field": str(col),
            "missingCount": missing,
            "missingRatio": safe_ratio(missing, total_rows),
        })
    record_missing = int(df.isna().any(axis=1).sum())
    return {
        "field": pd.DataFrame(field_rows, columns=["field", "missingCount", "missingRatio"]),
        "record": {
            "totalRecords": total_rows,
            "missingCount": record_missing,
            "missingRatio": safe_ratio(record_missing, total_rows),
        },
    }


def compute_correlation(df: pd.DataFrame, column_a, column_b, method: str = "pearson") -> float:
    """Correlation coefficient between two numerical fields (pearson or spearman)."""
    method = method.lower()
    if method not in VALID_CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，应为 pearson 或 spearman。")
    x = to_numeric_series(df, column_a).rename("x")
    y = to_numeric_series(df, column_b).rename("y")
    pair = pd.concat([x, y], axis=1).dropna()
    if len(pair) < 3:
        raise ValueError("有效样本不足，至少需要3条两字段均非空的记录。")
    return float(pair["x"].corr(pair["y"], method=method))

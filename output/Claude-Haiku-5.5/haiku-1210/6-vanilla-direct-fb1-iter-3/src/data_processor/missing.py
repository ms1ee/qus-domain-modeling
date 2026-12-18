"""缺失值统计与处理。"""
import pandas as pd
from pandas.api.types import is_numeric_dtype


def missing_statistics(df: pd.DataFrame) -> dict:
    """按字段与记录两个维度统计缺失情况。"""
    total = len(df)
    missing_counts = [int(v) for v in df.isna().sum().values]
    by_field = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数量": missing_counts,
    })
    by_field["缺失比例"] = by_field["缺失数量"].map(lambda n: n / total if total else 0.0)
    rec_missing = int(df.isna().any(axis=1).sum())
    by_record = {
        "总记录数": total,
        "含缺失值记录数": rec_missing,
        "含缺失值记录比例": rec_missing / total if total else 0.0,
    }
    return {"by_field": by_field, "by_record": by_record}


def _require_numeric(series: pd.Series, column) -> None:
    if not is_numeric_dtype(series):
        raise ValueError(f"字段 {column} 不是数值型，无法使用该填充方式")


def handle_missing_values_fill(df: pd.DataFrame, column, method: str) -> pd.DataFrame:
    """对指定字段进行缺失值处理，返回处理后的 DataFrame。

    method 取值：
      - "drop": 删除该字段为缺失值的记录
      - "mean": 均值填充（仅数值型）
      - "median": 中位数填充（仅数值型）
      - "mode": 众数填充
      - "value:<文本>": 自定义值填充（数值型字段会转换为数字）
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    result = df.copy()
    series = result[column]
    text = str(method).strip()

    if text == "drop":
        return result.dropna(subset=[column]).reset_index(drop=True)

    if text == "mean":
        _require_numeric(series, column)
        value = series.mean()
    elif text == "median":
        _require_numeric(series, column)
        value = series.median()
    elif text == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段全部为缺失值，无法计算众数")
        value = modes.iloc[0]
    elif text.startswith("value:"):
        raw = text[len("value:"):]
        if is_numeric_dtype(series):
            try:
                value = float(raw)
            except ValueError as exc:
                raise ValueError("数值型字段的填充值必须为数字") from exc
        else:
            value = raw
    else:
        raise ValueError(f"不支持的填充方式：{method}")

    if pd.isna(value):
        raise ValueError("无法计算有效的填充值（字段可能全部为缺失值）")
    result[column] = series.fillna(value)
    return result

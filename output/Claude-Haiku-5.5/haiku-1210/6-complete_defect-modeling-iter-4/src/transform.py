"""Row-column transformation: row-to-column aggregation and column-to-row (row-by-row) conversion."""
from typing import Sequence

import pandas as pd

MARK_MODES = {"none": "", "single": "'", "double": '"'}


def _check_columns(df: pd.DataFrame, columns: Sequence) -> None:
    for column in columns:
        if column not in df.columns:
            raise KeyError(f"字段不存在: {column}")


def _text(value) -> str:
    return "" if pd.isna(value) else str(value)


def row_to_column(df: pd.DataFrame, key_field: str, value_field: str, delimiter: str = ",",
                  connector: str = "", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Aggregate rows sharing the same key into one row.

    The values of value_field are wrapped with prefix/suffix and joined with
    delimiter + connector between consecutive items.
    """
    _check_columns(df, [key_field, value_field])
    if key_field == value_field:
        raise ValueError("关键字段与值字段不能相同")
    separator = delimiter + connector
    records = []
    for key, group in df[[key_field, value_field]].groupby(key_field, sort=False, dropna=False):
        items = [f"{prefix}{_text(value)}{suffix}" for value in group[value_field] if not pd.isna(value)]
        records.append({key_field: key, value_field: separator.join(items)})
    return pd.DataFrame(records, columns=[key_field, value_field])


def column_to_row(df: pd.DataFrame, columns: Sequence, delimiter: str = ",", connector: str = "",
                  prefix: str = "", suffix: str = "", mark_mode: str = "none",
                  include_field_names: bool = True) -> pd.DataFrame:
    """Row-by-row conversion: each data row becomes one text line.

    Every selected field becomes "<prefix><field><connector><mark><value><mark><suffix>",
    and items are joined with delimiter. mark_mode: "none", "single" or "double".
    """
    columns = list(columns)
    if not columns:
        raise ValueError("请至少选择一个字段")
    _check_columns(df, columns)
    if mark_mode not in MARK_MODES:
        raise ValueError(f"不支持的文本标记方式: {mark_mode}")
    quote = MARK_MODES[mark_mode]
    results = []
    for _, row in df[columns].iterrows():
        parts = []
        for column in columns:
            body = f"{quote}{_text(row[column])}{quote}"
            if include_field_names:
                body = f"{column}{connector}{body}"
            parts.append(f"{prefix}{body}{suffix}")
        results.append(delimiter.join(parts))
    return pd.DataFrame({"result": results}, columns=["result"])

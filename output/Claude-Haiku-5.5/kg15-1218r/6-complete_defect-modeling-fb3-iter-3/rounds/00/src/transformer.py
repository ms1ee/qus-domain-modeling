"""Row-column transformations: row-to-column, column-to-row and row-by-row text."""
from dataclasses import dataclass

import pandas as pd

TEXT_MARKS = {"single": "'", "double": '"', "none": ""}


@dataclass
class TransformationConfig:
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_marking_mode: str = "none"

    def __post_init__(self):
        if self.text_marking_mode not in TEXT_MARKS:
            raise ValueError("文本标记方式无效。")

    def wrap(self, value) -> str:
        mark = TEXT_MARKS[self.text_marking_mode]
        return f"{mark}{self.prefix}{value}{self.suffix}{mark}"


def row_to_column(df: pd.DataFrame, key_column: str, value_column: str, config: TransformationConfig) -> pd.DataFrame:
    """Group by the aggregation key and join the values of each group into one cell."""
    if key_column not in df.columns or value_column not in df.columns:
        raise ValueError("指定的字段不存在。")
    if key_column == value_column:
        raise ValueError("聚合关键字段与值字段不能相同。")
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        items = [config.wrap(v) for v in group[value_column] if not pd.isna(v)]
        joined = config.delimiter.join(items)
        rows.append({
            key_column: key,
            value_column: joined,
            "合并结果": f"{key}{config.connector}{joined}",
        })
    return pd.DataFrame(rows, columns=[key_column, value_column, "合并结果"])


def column_to_row(df: pd.DataFrame, id_column: str, value_columns, config: TransformationConfig) -> pd.DataFrame:
    """Convert selected columns into rows: one output row per (record, field)."""
    if id_column not in df.columns or any(c not in df.columns for c in value_columns):
        raise ValueError("指定的字段不存在。")
    records = []
    for _, row in df.iterrows():
        for column in value_columns:
            value = row[column]
            text = "" if pd.isna(value) else config.wrap(value)
            records.append({
                str(id_column): row[id_column],
                "字段": str(column),
                "值": text,
                "字段值": f"{column}{config.connector}{text}",
            })
    return pd.DataFrame(records, columns=[str(id_column), "字段", "值", "字段值"])


def row_by_row_text(df: pd.DataFrame, columns, config: TransformationConfig) -> pd.DataFrame:
    """Row-by-row mode: each record becomes one text string built from the selected columns."""
    if any(c not in df.columns for c in columns):
        raise ValueError("指定的字段不存在。")
    results = []
    for _, row in df[list(columns)].iterrows():
        pieces = [
            f"{column}{config.connector}{config.wrap(row[column])}"
            for column in columns
            if not pd.isna(row[column])
        ]
        results.append(config.delimiter.join(pieces))
    return pd.DataFrame({"转换结果": results})

"""Row-column transformation module (row-to-column aggregation and row-by-row text output)."""
from dataclasses import dataclass

import pandas as pd

MODE_ROW_TO_COLUMN = "row_to_column"
MODE_COLUMN_TO_ROW = "column_to_row"
MARK_CHARS = {"single": "'", "double": '"', "none": ""}
COMBINED_COLUMN = "组合文本"
ROW_TEXT_COLUMN = "行文本"


@dataclass
class TransformationConfig:
    """Configuration of a row-column transformation.

    delimiter: separator between items.
    connector: text placed between key and aggregated text (row-to-column),
               or between field name and value (column-to-row).
    prefix / suffix: wrap every item.
    text_marking_mode: 'single', 'double' or 'none' (column-to-row only).
    """
    mode: str = MODE_ROW_TO_COLUMN
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_marking_mode: str = "none"

    def validate(self) -> None:
        if self.mode not in (MODE_ROW_TO_COLUMN, MODE_COLUMN_TO_ROW):
            raise ValueError("不支持的转换模式。")
        if self.text_marking_mode not in MARK_CHARS:
            raise ValueError("不支持的文本标记方式。")
        if self.delimiter is None or self.delimiter == "":
            raise ValueError("分隔符不能为空。")


def _to_text(value) -> str:
    return "" if pd.isna(value) else str(value)


def rows_to_columns(df: pd.DataFrame, key_column: str, value_column: str,
                    config: TransformationConfig) -> pd.DataFrame:
    """Row-to-column conversion: values sharing the same key are aggregated into one cell."""
    config.validate()
    for col in (key_column, value_column):
        if col not in df.columns:
            raise KeyError(f"字段不存在：{col}")
    work = df[[key_column, value_column]]
    rows = []
    for key, group in work.groupby(key_column, sort=False, dropna=False):
        items = [f"{config.prefix}{_to_text(v)}{config.suffix}" for v in group[value_column]]
        aggregated = config.delimiter.join(items)
        rows.append({
            key_column: key,
            value_column: aggregated,
            COMBINED_COLUMN: f"{_to_text(key)}{config.connector}{aggregated}",
        })
    return pd.DataFrame(rows, columns=[key_column, value_column, COMBINED_COLUMN])


def columns_to_rows(df: pd.DataFrame, columns, config: TransformationConfig) -> pd.DataFrame:
    """Row-by-row conversion: each row becomes one text string built from the selected columns."""
    config.validate()
    if not columns:
        raise ValueError("请至少选择一个字段。")
    for col in columns:
        if col not in df.columns:
            raise KeyError(f"字段不存在：{col}")
    quote = MARK_CHARS[config.text_marking_mode]
    texts = []
    for _, row in df[list(columns)].iterrows():
        items = []
        for col in columns:
            item = f"{config.prefix}{quote}{_to_text(row[col])}{quote}{config.suffix}"
            if config.connector:
                item = f"{col}{config.connector}{item}"
            items.append(item)
        texts.append(config.delimiter.join(items))
    return pd.DataFrame({ROW_TEXT_COLUMN: texts}, columns=[ROW_TEXT_COLUMN])

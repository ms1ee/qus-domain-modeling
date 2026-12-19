"""Row-column transformation module (row-to-column aggregation and column-to-row row-by-row mode)."""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

MODE_ROW_TO_COLUMN = "row_to_column"
MODE_COLUMN_TO_ROW = "column_to_row"
MODES = (MODE_ROW_TO_COLUMN, MODE_COLUMN_TO_ROW)

RESULT_COLUMN = "合并结果"

DELIMITER_OPTIONS = [
    ("逗号", ","),
    ("分号", ";"),
    ("空格", " "),
    ("换行", "\n"),
    ("竖线", "|"),
    ("制表符", "\t"),
]

TEXT_MARK_OPTIONS = [
    ("不加标记", "none"),
    ("单引号", "single"),
    ("双引号", "double"),
]
TEXT_MARK_MODES = ("none", "single", "double")


@dataclass
class RowColumnTransformation:
    """Configuration of a row-column transformation.

    row_to_column: records are grouped by key_field; within a record the
        selected value fields are joined by connector; each record is wrapped
        with prefix/suffix; records of the same key are joined by delimiter.
    column_to_row: each row is converted to one text. Each selected field becomes
        (field_name + connector + value) when connector is set; the value is wrapped
        by text mark; items are wrapped with prefix/suffix and joined by delimiter.
    """
    mode: str
    key_field: str | None = None
    value_fields: list = field(default_factory=list)
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_mark_mode: str = "none"

    def validate(self, df: pd.DataFrame) -> None:
        if self.mode not in MODES:
            raise ValueError("转换模式无效")
        if not self.value_fields:
            raise ValueError("请至少选择一个参与转换的字段")
        if self.mode == MODE_ROW_TO_COLUMN and not self.key_field:
            raise ValueError("行转列模式必须指定聚合关键字段")
        if self.key_field and self.key_field in self.value_fields:
            raise ValueError("关键字段不能同时作为参与合并的字段")
        if self.text_mark_mode not in TEXT_MARK_MODES:
            raise ValueError("文本标记模式无效")
        needed = ([self.key_field] if self.key_field else []) + list(self.value_fields)
        missing = [c for c in needed if c not in df.columns]
        if missing:
            raise ValueError(f"字段不存在: {', '.join(str(c) for c in missing)}")


def _mark_text(text: str, mode: str) -> str:
    if mode == "single":
        return f"'{text}'"
    if mode == "double":
        return f'"{text}"'
    return text


def _row_to_column(df: pd.DataFrame, cfg: RowColumnTransformation) -> pd.DataFrame:
    rows = []
    for key, group in df.groupby(cfg.key_field, sort=False, dropna=False):
        items = []
        for _, record in group.iterrows():
            parts = [str(record[vf]) for vf in cfg.value_fields if pd.notna(record[vf])]
            if parts:
                items.append(f"{cfg.prefix}{cfg.connector.join(parts)}{cfg.suffix}")
        rows.append({cfg.key_field: key, RESULT_COLUMN: cfg.delimiter.join(items)})
    return pd.DataFrame(rows, columns=[cfg.key_field, RESULT_COLUMN])


def _column_to_row(df: pd.DataFrame, cfg: RowColumnTransformation) -> pd.DataFrame:
    results = []
    for _, record in df.iterrows():
        items = []
        for vf in cfg.value_fields:
            value = record[vf]
            if pd.isna(value):
                continue
            marked = _mark_text(str(value), cfg.text_mark_mode)
            content = f"{vf}{cfg.connector}{marked}" if cfg.connector else marked
            items.append(f"{cfg.prefix}{content}{cfg.suffix}")
        row = {RESULT_COLUMN: cfg.delimiter.join(items)}
        if cfg.key_field:
            row = {cfg.key_field: record[cfg.key_field], **row}
        results.append(row)
    columns = ([cfg.key_field] if cfg.key_field else []) + [RESULT_COLUMN]
    return pd.DataFrame(results, columns=columns)


def transform(df: pd.DataFrame, config: RowColumnTransformation) -> pd.DataFrame:
    """Execute row-column transformation and return the result DataFrame."""
    config.validate(df)
    if config.mode == MODE_ROW_TO_COLUMN:
        return _row_to_column(df, config)
    return _column_to_row(df, config)

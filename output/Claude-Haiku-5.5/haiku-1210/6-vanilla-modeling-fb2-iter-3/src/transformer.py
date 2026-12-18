"""行列转换模块：行转列（按关键字段聚合）与列转行（逐行拆分），支持分隔符识别、连接符、前后缀与文本标记。"""

import re
from dataclasses import dataclass

import pandas as pd

from utils import require_column

DELIMITER_CANDIDATES = (",", ";", " ", "\t")
TEXT_MARKS = {"none": ("", ""), "single": ("'", "'"), "double": ('"', '"')}


@dataclass
class TransformationConfig:
    """行列转换配置。

    delimiter：列转行使用的分隔符，None 表示自动识别。
    connector：行转列时多个值之间的连接符。
    prefix / suffix：每个值的前缀与后缀文本。
    text_marking：文本标记方式 none / single / double（仅列转行生效）。
    """
    delimiter: str | None = None
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_marking: str = "none"


def detect_delimiter(values) -> str:
    """自动识别最常见的分隔符（逗号/分号/空格/Tab），无法识别时默认逗号。"""
    counts = {d: 0 for d in DELIMITER_CANDIDATES}
    for value in values:
        if isinstance(value, str):
            for d in DELIMITER_CANDIDATES:
                counts[d] += value.count(d)
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else ","


def _to_text(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def split_values(text: str, delimiter: str) -> list[str]:
    """按分隔符拆分文本，去除空白项。"""
    if delimiter.isspace():
        parts = re.split(r"\s+", text.strip())
    else:
        parts = text.split(delimiter)
    return [p.strip() for p in parts if p.strip()]


def _validate_config(cfg: TransformationConfig) -> None:
    if cfg.text_marking not in TEXT_MARKS:
        raise ValueError("文本标记方式无效，请选择 none、single 或 double。")
    if cfg.delimiter is not None and cfg.delimiter not in DELIMITER_CANDIDATES:
        raise ValueError("分隔符无效。")


def _decorate(text: str, cfg: TransformationConfig) -> str:
    left, right = TEXT_MARKS[cfg.text_marking]
    return f"{cfg.prefix}{left}{text}{right}{cfg.suffix}"


def row_to_column(df: pd.DataFrame, key_column: str, value_columns: list[str],
                  config: TransformationConfig | None = None) -> pd.DataFrame:
    """行转列：按聚合关键字段分组，将各组的值字段合并为一个单元格。"""
    cfg = config or TransformationConfig()
    _validate_config(cfg)
    require_column(df, key_column)
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    for col in value_columns:
        require_column(df, col)
        if col == key_column:
            raise ValueError("值字段不能与聚合关键字段相同。")

    records = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        record = {key_column: key}
        for col in value_columns:
            items = []
            for value in group[col]:
                if pd.notna(value):
                    text = _to_text(value)
                    if text:
                        items.append(_decorate(text, cfg))
            record[col] = cfg.connector.join(items)
        records.append(record)
    return pd.DataFrame(records, columns=[key_column] + list(value_columns))


def column_to_row(df: pd.DataFrame, column: str,
                  config: TransformationConfig | None = None) -> pd.DataFrame:
    """列转行（逐行模式）：将字段中的分隔值拆分为多行，其余字段随之复制。"""
    cfg = config or TransformationConfig()
    _validate_config(cfg)
    require_column(df, column)
    delimiter = cfg.delimiter or detect_delimiter(df[column].dropna().tolist())

    records = []
    for _, row in df.iterrows():
        raw = row[column]
        text = _to_text(raw) if pd.notna(raw) else ""
        items = split_values(text, delimiter) if text else [""]
        for item in items:
            record = row.to_dict()
            record[column] = _decorate(item, cfg)
            records.append(record)
    return pd.DataFrame(records, columns=list(df.columns))

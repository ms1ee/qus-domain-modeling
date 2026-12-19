"""数据格式操作：行转列（透视）、列转行（分隔符拆分）、逐行文本合并（含文本限定符）。"""
from __future__ import annotations

from typing import List, Optional, Sequence

import pandas as pd

from validators import ValidationError

DELIMITER_OPTIONS = {"comma": ",", "semicolon": ";", "space": " ", "tab": "\t"}
DELIMITER_NAMES = {",": "逗号", ";": "分号", " ": "空格", "\t": "制表符"}
DELIMITER_CANDIDATES = [",", ";", "\t", " "]
QUALIFIER_MODES = {
    "none": "不加引号",
    "double_all": "全部加双引号",
    "double_minimal": "仅必要时加双引号",
    "single_all": "全部加单引号",
}
_SEQ_COLUMN = "__seq__"
_EMPTY_KEY = "(空)"


def delimiter_name(delimiter: Optional[str]) -> str:
    if delimiter is None:
        return "未识别"
    return DELIMITER_NAMES.get(delimiter, repr(delimiter))


def detect_delimiter(series: pd.Series) -> Optional[str]:
    """自动识别常见分隔符（逗号/分号/空格/制表符），返回出现次数最多的分隔符；无则返回 None。"""
    sample = series.dropna().astype(str).head(500)
    best: Optional[str] = None
    best_count = 0
    for candidate in DELIMITER_CANDIDATES:
        count = sum(text.count(candidate) for text in sample)
        if count > best_count:
            best, best_count = candidate, count
    return best


def _check_columns(df: pd.DataFrame, columns: Sequence[str]) -> None:
    for column in columns:
        if column not in df.columns:
            raise ValidationError(f"字段不存在：{column}")


def row_to_column(
    df: pd.DataFrame,
    key_column: str,
    value_columns: Sequence[str],
    connector: str = "_",
    prefix: str = "",
    suffix: str = "",
) -> pd.DataFrame:
    """行转列：以聚合关键字段分组，同一键下按出现顺序将值展开为多列。

    新列名格式为 {prefix}{值字段}{connector}{序号}{suffix}。
    """
    _check_columns(df, [key_column, *value_columns])
    value_columns = list(value_columns)
    if not value_columns:
        raise ValidationError("请至少选择一个值字段")
    if key_column in value_columns:
        raise ValidationError("值字段不能与聚合关键字段相同")

    work = df[[key_column] + value_columns].copy()
    work[key_column] = work[key_column].map(lambda v: _EMPTY_KEY if pd.isna(v) else str(v))
    work[_SEQ_COLUMN] = work.groupby(key_column, sort=False).cumcount() + 1

    pieces = []
    for value_column in value_columns:
        wide = work.pivot(index=key_column, columns=_SEQ_COLUMN, values=value_column)
        wide.columns = [f"{prefix}{value_column}{connector}{int(seq)}{suffix}" for seq in wide.columns]
        pieces.append(wide)
    result = pd.concat(pieces, axis=1)
    result.columns.name = None
    return result.reset_index()


def column_to_row(df: pd.DataFrame, column: str, delimiter: Optional[str] = None) -> pd.DataFrame:
    """列转行：按分隔符拆分单元格内容并展开为多行。delimiter 为 None 时自动识别。"""
    _check_columns(df, [column])
    delim = delimiter if delimiter else detect_delimiter(df[column])
    if delim is None:
        raise ValidationError("未识别到分隔符，请手动指定分隔符")

    def split_cell(value):
        if pd.isna(value):
            return [None]
        text = str(value)
        parts = text.split() if delim == " " else text.split(delim)
        parts = [p.strip() for p in parts if p.strip() != ""]
        return parts if parts else [None]

    result = df.copy()
    result[column] = df[column].map(split_cell)
    return result.explode(column, ignore_index=True)


def apply_text_qualifier(text: str, qualifier: str, delimiter: str) -> str:
    """按文本限定符模式为文本添加引号。"""
    if qualifier == "none":
        return text
    if qualifier == "double_all":
        return '"' + text.replace('"', '""') + '"'
    if qualifier == "single_all":
        return "'" + text.replace("'", "''") + "'"
    if qualifier == "double_minimal":
        if any(ch in text for ch in (delimiter, '"', "\n", "\r")):
            return '"' + text.replace('"', '""') + '"'
        return text
    raise ValidationError("不支持的文本限定符")


def rows_to_text(
    df: pd.DataFrame,
    columns: Sequence[str],
    delimiter: str = ",",
    connector: str = ":",
    include_names: bool = False,
    prefix: str = "",
    suffix: str = "",
    qualifier: str = "none",
    output_column: str = "合并文本",
) -> pd.DataFrame:
    """逐行模式：将每行所选字段按分隔符拼接为一段文本，支持字段名连接符、前后缀与文本限定符。"""
    columns = list(columns)
    if not columns:
        raise ValidationError("请至少选择一个字段")
    _check_columns(df, columns)
    if qualifier not in QUALIFIER_MODES:
        raise ValidationError("不支持的文本限定符")
    if not delimiter:
        raise ValidationError("分隔符不能为空")

    lines: List[str] = []
    for row in df[columns].itertuples(index=False, name=None):
        items = []
        for name, value in zip(columns, row):
            text = "" if pd.isna(value) else str(value)
            text = f"{prefix}{text}{suffix}"
            if include_names:
                text = f"{name}{connector}{text}"
            items.append(apply_text_qualifier(text, qualifier, delimiter))
        lines.append(delimiter.join(items))
    result = df.copy()
    result[output_column] = lines
    return result

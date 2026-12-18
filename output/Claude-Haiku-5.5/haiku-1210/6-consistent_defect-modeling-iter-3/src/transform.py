"""行列转换模块：行转列（按聚合键聚合）与列转行（逐行合并）。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

import pandas as pd

ROW_TO_COLUMN = "row_to_column"
COLUMN_TO_ROW = "column_to_row"
RESULT_COLUMN = "转换结果"
TEXT_MARKING: Dict[str, Tuple[str, str]] = {
    "none": ("", ""),
    "single": ("'", "'"),
    "double": ('"', '"'),
}
DELIMITER_OPTIONS: List[Tuple[str, str]] = [
    (",", "逗号 ,"),
    (";", "分号 ;"),
    ("|", "竖线 |"),
    ("\t", "制表符"),
    (" ", "空格"),
]
DELIMITER_VALUES = [value for value, _ in DELIMITER_OPTIONS]


@dataclass
class TransformationConfig:
    """转换配置。

    行转列：值之间使用 delimiter + connector 连接。
    列转行：固定使用逗号作为分隔符，值之间使用 "," + connector 连接，并可添加文本标记。
    """
    mode: str = COLUMN_TO_ROW
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_marking_mode: str = "none"


def _validate_config(config: TransformationConfig) -> None:
    if config.mode not in (ROW_TO_COLUMN, COLUMN_TO_ROW):
        raise ValueError("转换模式不合法。")
    if config.text_marking_mode not in TEXT_MARKING:
        raise ValueError("文本标记方式必须为 none、single 或 double。")
    if config.mode == ROW_TO_COLUMN and config.delimiter not in DELIMITER_VALUES:
        raise ValueError("分隔符不在可选范围内。")


def row_to_column(df: pd.DataFrame, key_column: str, value_column: str,
                  config: TransformationConfig) -> pd.DataFrame:
    """行转列：按聚合键分组，将每组的值字段合并为一个单元格。"""
    _validate_config(config)
    for column in (key_column, value_column):
        if column not in df.columns:
            raise ValueError(f"字段 '{column}' 不存在。")
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    join_text = config.delimiter + config.connector
    rows = []
    for key, group in df.groupby(key_column, sort=False):
        items = [str(v) for v in group[value_column] if not pd.isna(v)]
        rows.append({
            key_column: key,
            value_column: config.prefix + join_text.join(items) + config.suffix,
        })
    return pd.DataFrame(rows, columns=[key_column, value_column])


def column_to_row(df: pd.DataFrame, columns: List[str],
                  config: TransformationConfig) -> pd.DataFrame:
    """列转行（逐行模式）：每条记录的所选字段合并为一个以逗号分隔的字符串。"""
    _validate_config(config)
    for column in columns:
        if column not in df.columns:
            raise ValueError(f"字段 '{column}' 不存在。")
    if not columns:
        raise ValueError("请至少选择一个参与转换的字段。")
    left, right = TEXT_MARKING[config.text_marking_mode]
    join_text = "," + config.connector
    results = []
    for _, row in df[columns].iterrows():
        items = [f"{left}{value}{right}" for value in row.tolist() if not pd.isna(value)]
        results.append(config.prefix + join_text.join(items) + config.suffix)
    return pd.DataFrame({RESULT_COLUMN: results}, columns=[RESULT_COLUMN])

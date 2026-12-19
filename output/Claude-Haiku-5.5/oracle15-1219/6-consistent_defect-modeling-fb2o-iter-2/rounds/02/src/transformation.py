"""数据格式操作之行列转换模块。"""

from dataclasses import dataclass
from typing import List, Optional

import pandas as pd

DELIMITER_OPTIONS = [
    ("逗号 ,", ","),
    ("分号 ;", ";"),
    ("竖线 |", "|"),
    ("空格", " "),
    ("制表符", "\t"),
    ("换行符", "\n"),
]
TEXT_MARKING_MODES = {
    "none": "不加标记",
    "single": "单引号 'value'",
    "double": "双引号 \"value\"",
}
ROW_DELIMITER = ","
RESULT_COLUMN_ROW = "转换结果"
RESULT_COLUMN_AGG = "聚合结果"


@dataclass
class TransformationConfig:
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_marking_mode: str = "none"

    def validate(self) -> None:
        if self.text_marking_mode not in TEXT_MARKING_MODES:
            raise ValueError("文本标记模式无效，应为 none、single 或 double。")
        if not self.delimiter:
            raise ValueError("分隔符不能为空。")


def _check_columns(df: pd.DataFrame, columns: List[str]) -> None:
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"字段不存在：{', '.join(missing)}")


def _to_text(value) -> Optional[str]:
    if pd.isna(value):
        return None
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _mark(text: str, mode: str) -> str:
    if mode == "single":
        return "'" + text.replace("'", "''") + "'"
    if mode == "double":
        return '"' + text.replace('"', '""') + '"'
    return text


def row_to_column(df: pd.DataFrame, key_columns: List[str], value_columns: List[str],
                  config: TransformationConfig) -> pd.DataFrame:
    """行转列：按聚合键分组，将值字段内容用分隔符合并为一个单元格。

    同一行多个值字段之间使用连接符（connector）连接；每行的内容加上前后缀后，
    以分隔符（delimiter）汇总到同一聚合键下。
    """
    config.validate()
    if not key_columns:
        raise ValueError("请至少选择一个聚合键字段。")
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    _check_columns(df, key_columns + value_columns)
    if set(key_columns) & set(value_columns):
        raise ValueError("聚合键字段与值字段不能重复。")

    keys, elements = [], []
    n_keys = len(key_columns)
    for record in df[key_columns + value_columns].itertuples(index=False, name=None):
        key = tuple(record[:n_keys])
        parts = [_to_text(v) for v in record[n_keys:]]
        parts = [p for p in parts if p]
        if not parts:
            continue
        keys.append(key)
        elements.append(config.prefix + config.connector.join(parts) + config.suffix)
    if not elements:
        raise ValueError("没有可转换的数据。")

    work = pd.DataFrame(keys, columns=key_columns)
    work["__element"] = elements
    grouped = work.groupby(key_columns, sort=False, dropna=False)["__element"].agg(
        lambda s: config.delimiter.join(s)
    )
    result = grouped.reset_index().rename(columns={"__element": RESULT_COLUMN_AGG})
    return result


def column_to_row(df: pd.DataFrame, value_columns: List[str],
                  config: TransformationConfig) -> pd.DataFrame:
    """列转行（逐行模式）：每行的所选字段值以逗号拼接为一个字符串。

    每个元素加上前后缀并按文本标记模式（无/单引号/双引号）处理，分隔符固定为逗号。
    """
    config.validate()
    if not value_columns:
        raise ValueError("请至少选择一个字段。")
    _check_columns(df, value_columns)

    results = []
    for record in df[value_columns].itertuples(index=False, name=None):
        items = []
        for value in record:
            text = _to_text(value)
            if text is None or text == "":
                continue
            items.append(_mark(config.prefix + text + config.suffix, config.text_marking_mode))
        results.append(ROW_DELIMITER.join(items))
    result = df.copy()
    result[RESULT_COLUMN_ROW] = results
    return result

"""Row-column transformation: row-to-column pivoting and column-to-row splitting."""
from dataclasses import dataclass
from typing import Iterable, List, Optional

import pandas as pd

SPREAD_MODE = "spread"
JOIN_MODE = "join"

DELIMITER_CHOICES = {",": "逗号 ,", ";": "分号 ;", " ": "空格", "\t": "Tab制表符"}
AUTO_DELIMITER_CANDIDATES = [";", ",", "\t", " "]

TEXT_MARK_MODES = {
    "none": "不添加文本标记",
    "double": '双引号 "文本"',
    "single": "单引号 '文本'",
    "csv": "CSV风格（仅当内容含分隔符、引号或换行时加双引号）",
    "bracket": "方括号 [文本]",
}


@dataclass
class TransformationConfig:
    delimiter: Optional[str] = None      # None 表示自动识别
    connector: str = ""                  # 中间连接符
    prefix: str = ""                     # 前缀文本
    suffix: str = ""                     # 后缀文本
    text_marking_mode: str = "none"      # 文本标记模式

    def validate(self) -> None:
        if self.delimiter is not None and self.delimiter not in DELIMITER_CHOICES:
            raise ValueError("不支持的分隔符，仅支持逗号、分号、空格和Tab。")
        if self.text_marking_mode not in TEXT_MARK_MODES:
            raise ValueError(f"不支持的文本标记模式：{self.text_marking_mode}")


def _check_columns(df: pd.DataFrame, columns: Iterable[str]) -> None:
    for col in columns:
        if col not in df.columns:
            raise ValueError(f"字段不存在：{col}")


def detect_delimiter(values: Iterable) -> str:
    """自动识别分隔符：统计候选分隔符出现次数，取出现最多者。"""
    counts = {d: 0 for d in AUTO_DELIMITER_CANDIDATES}
    for value in values:
        if pd.isna(value):
            continue
        text = str(value)
        for delimiter in counts:
            counts[delimiter] += text.count(delimiter)
    best = max(counts, key=lambda d: counts[d])
    if counts[best] == 0:
        raise ValueError("无法自动识别分隔符（未发现逗号、分号、空格或Tab），请手动指定。")
    return best


def apply_text_marking(text: str, mode: str, delimiter: Optional[str] = None) -> str:
    if mode == "none":
        return text
    if mode == "double":
        return '"' + text.replace('"', '""') + '"'
    if mode == "single":
        return "'" + text.replace("'", "''") + "'"
    if mode == "bracket":
        return "[" + text + "]"
    if mode == "csv":
        special = ['"', "\n", "\r"]
        if delimiter:
            special.append(delimiter)
        if any(ch in text for ch in special):
            return '"' + text.replace('"', '""') + '"'
        return text
    raise ValueError(f"不支持的文本标记模式：{mode}")


def split_cell_value(value, delimiter: str) -> List[str]:
    if pd.isna(value):
        return []
    text = str(value)
    if delimiter == " ":
        parts = text.split()
    else:
        parts = [part.strip() for part in text.split(delimiter)]
    return [part for part in parts if part != ""]


def row_to_column(df: pd.DataFrame, key_column: str, value_column: str,
                  config: Optional[TransformationConfig] = None,
                  mode: str = SPREAD_MODE) -> pd.DataFrame:
    """行转列：按聚合键汇总值字段。
    spread：同一键的值依次展开为 值字段_1, 值字段_2 ...
    join：同一键的值使用连接符拼接为单列。
    前缀和后缀作用于每个值。
    """
    config = config or TransformationConfig()
    config.validate()
    _check_columns(df, [key_column, value_column])
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    if mode not in (SPREAD_MODE, JOIN_MODE):
        raise ValueError("不支持的行转列模式。")

    mask = df[key_column].notna() & df[value_column].notna()
    work = df.loc[mask, [key_column, value_column]].copy()
    if work.empty:
        raise ValueError("没有可转换的数据（聚合键或值字段全部为空）。")
    work[value_column] = work[value_column].map(
        lambda v: f"{config.prefix}{v}{config.suffix}")

    if mode == JOIN_MODE:
        joined = (work.groupby(key_column, sort=False)[value_column]
                  .agg(lambda s: config.connector.join(s.astype(str)))
                  .reset_index())
        return joined

    work = work.reset_index(drop=True)
    work["_序号"] = work.groupby(key_column, sort=False).cumcount() + 1
    wide = work.pivot(index=key_column, columns="_序号", values=value_column)
    wide.columns = [f"{value_column}_{int(c)}" for c in wide.columns]
    return wide.reset_index()


def column_to_row(df: pd.DataFrame, column: str,
                  config: Optional[TransformationConfig] = None) -> pd.DataFrame:
    """列转行：按分隔符拆分单元格内容，每个子项生成一行，其他字段保持复制。
    每个子项的格式为：前缀 + 连接符 + 文本标记(子项) + 后缀。
    """
    config = config or TransformationConfig()
    config.validate()
    _check_columns(df, [column])
    delimiter = config.delimiter or detect_delimiter(df[column].dropna().tolist())

    records = []
    for _, row in df.iterrows():
        base = row.to_dict()
        items = split_cell_value(base[column], delimiter)
        if not items:
            records.append(base)
            continue
        for item in items:
            record = dict(base)
            marked = apply_text_marking(item, config.text_marking_mode, delimiter)
            record[column] = f"{config.prefix}{config.connector}{marked}{config.suffix}"
            records.append(record)
    return pd.DataFrame(records, columns=list(df.columns))

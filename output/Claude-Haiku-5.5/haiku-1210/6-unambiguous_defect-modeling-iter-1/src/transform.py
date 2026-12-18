"""行列转换模块：行转列（按关键字段聚合）与列转行（按分隔符拆分为多行），支持连接符、前后缀与文本标记。"""

import re

import pandas as pd

from cli_utils import ValidationError

DELIMITER_LABELS = {",": "逗号(,)", ";": "分号(;)", " ": "空格( )", "\t": "制表符(Tab)"}
TEXT_MARK_LABELS = {
    "none": "不加标记",
    "double": '双引号 "值"',
    "single": "单引号 '值'",
    "non_numeric_double": "仅对非数值加双引号",
}


def parse_delimiter(text: str) -> str:
    """将用户输入解析为分隔符符号。"""
    key = text.strip().lower()
    mapping = {
        ",": ",", "，": ",", "comma": ",", "逗号": ",",
        ";": ";", "；": ";", "semicolon": ";", "分号": ";",
        " ": " ", "space": " ", "空格": " ",
        "tab": "\t", "\\t": "\t", "制表符": "\t",
    }
    if key in mapping:
        return mapping[key]
    raise ValidationError("不支持的分隔符，请输入 逗号 / 分号 / 空格 / tab。")


def detect_delimiter(series: pd.Series):
    """自动识别常见分隔符（逗号、分号、空格、Tab），返回出现次数最多者；无则返回 None。"""
    counts = {d: 0 for d in DELIMITER_LABELS}
    for value in series.dropna().astype(str):
        for d in counts:
            counts[d] += value.count(d)
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else None


def split_text(value, delimiter: str) -> list:
    text = str(value)
    if delimiter == " ":
        parts = re.split(r"\s+", text.strip())
    else:
        parts = text.split(delimiter)
    return [p.strip() for p in parts if p.strip()]


def apply_text_mark(value, mode: str) -> str:
    """按文本标记方式包装值。"""
    text = str(value)
    if mode == "none":
        return text
    if mode == "double":
        return f'"{text}"'
    if mode == "single":
        return f"'{text}'"
    if mode == "non_numeric_double":
        try:
            float(text)
            return text
        except ValueError:
            return f'"{text}"'
    raise ValueError(f"不支持的文本标记方式：{mode}")


def column_to_row(df: pd.DataFrame, column: str, delimiter=None, prefix: str = "",
                  suffix: str = "", text_mark: str = "none") -> pd.DataFrame:
    """列转行：将字段中以分隔符连接的值拆分为多行，其余字段保持不变。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
        if delimiter is None:
            raise ValidationError("未能自动识别分隔符，请手动指定。")
    records = []
    for _, row in df.iterrows():
        cell = row[column]
        if pd.isna(cell):
            continue
        for part in split_text(cell, delimiter):
            new_row = row.to_dict()
            new_row[column] = f"{prefix}{apply_text_mark(part, text_mark)}{suffix}"
            records.append(new_row)
    return pd.DataFrame(records, columns=list(df.columns))


def row_to_column(df: pd.DataFrame, key_column: str, value_columns: list, connector: str = ",",
                  prefix: str = "", suffix: str = "", text_mark: str = "none") -> pd.DataFrame:
    """行转列：按关键字段聚合多行，各值字段的取值以连接符合并为一个单元格。"""
    if key_column not in df.columns:
        raise ValueError(f"关键字段不存在：{key_column}")
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    if key_column in value_columns:
        raise ValueError("关键字段不能同时作为值字段。")
    for col in value_columns:
        if col not in df.columns:
            raise ValueError(f"值字段不存在：{col}")
    records = []
    for key, group in df.groupby(key_column, sort=False):
        record = {key_column: key}
        for col in value_columns:
            items = [f"{prefix}{apply_text_mark(v, text_mark)}{suffix}" for v in group[col].dropna()]
            record[col] = connector.join(items)
        records.append(record)
    return pd.DataFrame(records, columns=[key_column] + list(value_columns))

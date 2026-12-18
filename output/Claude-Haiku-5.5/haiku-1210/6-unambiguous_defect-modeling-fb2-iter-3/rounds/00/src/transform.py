"""行列转换模块：行转列（聚合）与列转行（逐行拆分）。"""
import re

import pandas as pd

DELIMITER_OPTIONS = {
    "逗号 (,)": ",",
    "分号 (;)": ";",
    "空格": " ",
    "制表符 (Tab)": "\t",
    "全角逗号 (，)": "，",
    "全角分号 (；)": "；",
}
QUOTE_MODES = ("none", "double", "single", "minimal")
_MINIMAL_TRIGGER = re.compile(r"[\s\",;'，；]")


def delimiter_name(delimiter):
    for name, char in DELIMITER_OPTIONS.items():
        if char == delimiter:
            return name
    return repr(delimiter)


def detect_delimiter(values):
    """自动识别常见分隔符（逗号/分号/空格/Tab 等），无法识别时返回 None。"""
    counts = {char: 0 for char in DELIMITER_OPTIONS.values()}
    for value in values:
        text = str(value)
        for char in counts:
            counts[char] += text.count(char)
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else None


def _require_columns(df, *columns):
    for column in columns:
        if column not in df.columns:
            raise KeyError(f"字段不存在：{column}")


def row_to_column(df, key, value_col, connector="", prefix="", suffix="", expand=False):
    """行转列。

    expand=False: 同一关键字段下的值用 connector 连接为一个单元格。
    expand=True : 同一关键字段下的值依次展开为 value_col_1, value_col_2 ... 多列。
    prefix/suffix 会加在每个值的前后。
    """
    _require_columns(df, key, value_col)
    if key == value_col:
        raise ValueError("聚合关键字段与值字段不能相同。")
    work = df[[key, value_col]].copy()
    work[key] = work[key].where(work[key].notna(), "缺失值")
    work[value_col] = work[value_col].map(
        lambda v: "" if pd.isna(v) else f"{prefix}{v}{suffix}"
    )
    if not expand:
        grouped = work.groupby(key, sort=False)[value_col].agg(lambda s: connector.join(s))
        return grouped.reset_index()
    work["__seq"] = work.groupby(key, sort=False).cumcount() + 1
    wide = work.pivot(index=key, columns="__seq", values=value_col)
    wide.columns = [f"{value_col}_{int(i)}" for i in wide.columns]
    wide.columns.name = None
    return wide.reset_index()


def _split_value(value, delimiter):
    if pd.isna(value):
        return []
    parts = [p.strip() for p in str(value).split(delimiter)]
    return [p for p in parts if p]


def apply_quote(text, mode):
    """文本标记：none 不加引号；double 全部双引号；single 全部单引号；minimal 按需双引号。"""
    if mode == "none":
        return text
    if mode == "double":
        return '"' + text.replace('"', '""') + '"'
    if mode == "single":
        return "'" + text.replace("'", "''") + "'"
    if mode == "minimal":
        if _MINIMAL_TRIGGER.search(text):
            return '"' + text.replace('"', '""') + '"'
        return text
    raise ValueError(f"不支持的文本标记模式：{mode}")


def column_to_row(df, column, delimiter=None, connector="", prefix="", suffix="", quote_mode="none"):
    """列转行（逐行模式）：按分隔符将单元格拆分为多行，其他字段保持复制。

    prefix + connector + 值 + suffix 为输出格式，quote_mode 为文本标记模式。
    delimiter 为空时自动识别。
    """
    _require_columns(df, column)
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记模式：{quote_mode}")
    if delimiter is None:
        delimiter = detect_delimiter(df[column].dropna())
        if delimiter is None:
            raise ValueError("无法自动识别分隔符，请手动指定。")
    result = df.copy()
    result[column] = result[column].map(lambda v: _split_value(v, delimiter))
    result = result.explode(column, ignore_index=True)
    result[column] = result[column].map(
        lambda v: apply_quote(f"{prefix}{connector}{v}{suffix}", quote_mode) if pd.notna(v) else v
    )
    return result

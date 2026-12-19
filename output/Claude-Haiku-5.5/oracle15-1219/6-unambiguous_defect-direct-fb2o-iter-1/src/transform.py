"""行列转换模块：行转列、列转行（分隔值拆分）、多列转键值行及文本标记。"""
import pandas as pd

DELIMITERS = {",": "逗号", ";": "分号", " ": "空格", "\t": "制表符"}
QUOTE_MODES = ("none", "double", "single", "auto")


def _check_columns(df, columns):
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"字段不存在：{', '.join(map(str, missing))}。")


def detect_delimiter(series):
    """自动识别常见分隔符（逗号、分号、空格、制表符）。

    优先选择出现次数最多的非空格分隔符；仅存在空格时返回空格；均不存在返回 None。
    """
    counts = {d: 0 for d in DELIMITERS}
    for value in series.dropna().astype(str):
        for d in DELIMITERS:
            counts[d] += value.count(d)
    non_space = {d: c for d, c in counts.items() if d != " "}
    best = max(non_space, key=non_space.get)
    if non_space[best] > 0:
        return best
    if counts[" "] > 0:
        return " "
    return None


def apply_text_marking(value, mode="none"):
    """文本标记：none（不加引号）、double（双引号）、single（单引号）、
    auto（仅当内容包含分隔符、引号、空白时加双引号）。"""
    if mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记模式：{mode}。")
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return value
    text = str(value)
    if mode == "none":
        return text
    if mode == "single":
        return "'" + text.replace("'", "''") + "'"
    needs_quote = mode == "double" or any(ch in text for ch in ' ,;\t"\'\n')
    if mode == "auto" and not needs_quote:
        return text
    return '"' + text.replace('"', '""') + '"'


def row_to_column(df, key_columns, value_column, mode="wide", connector=", ", prefix="", suffix=""):
    """行转列。

    mode="wide"：同一关键字段组合下的值依次展开为 {值字段}_1、{值字段}_2 ...
    mode="join"：同一关键字段组合下的值用连接符合并为一个单元格。
    """
    key_columns = list(key_columns)
    if not key_columns:
        raise ValueError("请至少选择一个聚合关键字段。")
    _check_columns(df, key_columns + [value_column])
    if value_column in key_columns:
        raise ValueError("值字段不能同时作为关键字段。")
    if mode not in ("wide", "join"):
        raise ValueError("转换模式仅支持 wide 或 join。")
    work = df[key_columns + [value_column]].dropna(subset=[value_column]).copy()
    if work.empty:
        raise ValueError("值字段没有有效数据。")
    work["_val"] = [f"{prefix}{v}{suffix}" for v in work[value_column]]
    if mode == "join":
        merged = (work.groupby(key_columns, sort=False, dropna=False)["_val"]
                  .agg(lambda s: connector.join(s.tolist()))
                  .reset_index())
        return merged.rename(columns={"_val": value_column})
    work["_seq"] = work.groupby(key_columns, sort=False, dropna=False).cumcount() + 1
    wide = work.set_index(key_columns + ["_seq"])["_val"].unstack("_seq")
    wide.columns = [f"{value_column}_{int(c)}" for c in wide.columns]
    return wide.reset_index()


def column_to_row(df, column, delimiter=None, quote_mode="none", prefix="", suffix=""):
    """列转行（分隔值拆分为多行）。delimiter 为 None 时自动识别分隔符。"""
    _check_columns(df, [column])
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记模式：{quote_mode}。")
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
        if delimiter is None:
            raise ValueError("未能自动识别分隔符，请手动指定分隔符。")

    def split_cell(value):
        if value is None or (not isinstance(value, str) and pd.isna(value)):
            return [value]
        parts = [p.strip() for p in str(value).split(delimiter)]
        parts = [p for p in parts if p != ""]
        if not parts:
            return [value]
        return [f"{prefix}{apply_text_marking(p, quote_mode)}{suffix}" for p in parts]

    result = df.copy()
    result[column] = df[column].map(split_cell)
    return result.explode(column, ignore_index=True)


def melt_columns(df, id_columns, value_columns, var_name="字段", value_name="值"):
    """多列转键值行：将指定的多个列转换为 (字段, 值) 形式的行。"""
    id_columns = list(id_columns)
    value_columns = list(value_columns)
    if not value_columns:
        raise ValueError("请至少选择一个需要转换的字段。")
    _check_columns(df, id_columns + value_columns)
    return df.melt(id_vars=id_columns, value_vars=value_columns,
                   var_name=var_name, value_name=value_name)

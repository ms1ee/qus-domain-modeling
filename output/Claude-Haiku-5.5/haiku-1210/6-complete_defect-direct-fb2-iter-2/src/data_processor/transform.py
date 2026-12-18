"""行列转换模块：行转列（聚合）与列转行（逐列 / 按行模式）。"""
import pandas as pd

from src.data_processor._utils import ensure_columns

COLUMN_TO_ROW_MODES = ("melt", "rowwise")
QUOTE_MODES = ("none", "single", "double")


def _text(value):
    return "" if pd.isna(value) else str(value)


def _quote(text, quote):
    if quote == "single":
        return f"'{text}'"
    if quote == "double":
        return f"\"{text}\""
    return text


def _join_items(items, delimiter, connector):
    """以分隔符连接各项，连接符插入在分隔符两侧。"""
    return f"{connector}{delimiter}{connector}".join(items)


def row_to_column(df, key_columns, value_column, delimiter=",", connector="",
                  prefix="", suffix="", output_column=None):
    """行转列（聚合）：按聚合键分组，将值字段的各条记录合并为一个文本。

    每个值的形式为 prefix + 值 + suffix，各项之间以 delimiter 分隔，
    分隔符两侧插入 connector。
    """
    keys = ensure_columns(df, key_columns)
    value = ensure_columns(df, [value_column])[0]
    if value in keys:
        raise ValueError("值字段不能同时作为聚合键。")
    out_name = output_column or f"{value}_合并"

    def _aggregate(values):
        items = [f"{prefix}{_text(v)}{suffix}" for v in values if not pd.isna(v)]
        return _join_items(items, delimiter, connector)

    grouped = df.groupby(keys, dropna=False, sort=False)[value].apply(_aggregate)
    return grouped.reset_index(name=out_name)


def column_to_row(df, value_columns, id_columns=None, mode="melt", delimiter=",",
                  connector="", prefix="", suffix="", quote="none",
                  output_column="合并结果"):
    """列转行。

    mode="melt"：逐列转行，输出为长表（字段、值），保留标识字段。
    mode="rowwise"：按行模式，将每条记录的值字段合并为一个文本，
                    文本字段按 quote 设置添加单引号 / 双引号标记。
    """
    values = ensure_columns(df, value_columns)
    ids = ensure_columns(df, list(id_columns)) if id_columns else []
    overlap = set(ids) & set(values)
    if overlap:
        raise ValueError("标识字段与转换字段不能重复：" + "、".join(map(str, overlap)))
    if mode not in COLUMN_TO_ROW_MODES:
        raise ValueError("转换模式仅支持 melt（逐列转行）或 rowwise（按行模式）。")
    if quote not in QUOTE_MODES:
        raise ValueError("文本标记仅支持 none、single、double。")

    if mode == "melt":
        result = df.melt(id_vars=ids if ids else None, value_vars=values,
                         var_name="字段", value_name="值")
        return result.reset_index(drop=True)

    if df.empty:
        raise ValueError("数据为空，无法进行按行转换。")

    def _row_text(row):
        items = []
        for col in values:
            v = row[col]
            if pd.isna(v):
                continue
            text = _text(v)
            if isinstance(v, str):
                text = _quote(text, quote)
            items.append(f"{prefix}{text}{suffix}")
        return _join_items(items, delimiter, connector)

    merged = df.apply(_row_text, axis=1)
    if ids:
        result = df[ids].copy()
    else:
        result = pd.DataFrame(index=df.index)
    result[output_column] = merged
    return result.reset_index(drop=True)

"""行列转换模块：行转列（聚合）与列转行（逐行文本生成）。"""

import pandas as pd

TEXT_MARK_CHARS = {"none": "", "single": "'", "double": '"'}


def _check_columns(df, columns):
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError("字段不存在：" + "、".join(str(c) for c in missing))


def _cell_text(value):
    if value is None:
        return ""
    if pd.api.types.is_scalar(value) and pd.isna(value):
        return ""
    return str(value)


def row_to_column(df, key_columns, value_column, delimiter=",", connector="",
                  prefix="", suffix=""):
    """行转列：按聚合关键字段分组，将同组的值合并为一个单元格。

    每个值按 prefix + 值 + suffix 格式化后以 delimiter 连接；
    若设置 connector，则在关键字段与合并结果之间插入连接符。
    返回包含 "键" 与 "合并结果" 两列的 DataFrame。
    """
    if isinstance(key_columns, str):
        key_columns = [key_columns]
    key_columns = list(key_columns)
    if not key_columns:
        raise ValueError("请至少指定一个聚合关键字段。")
    _check_columns(df, key_columns + [value_column])
    if value_column in key_columns:
        raise ValueError("值字段不能与聚合关键字段相同。")
    rows = []
    grouped = df[key_columns + [value_column]].groupby(key_columns, sort=False, dropna=False)
    for key, group in grouped:
        key_tuple = key if isinstance(key, tuple) else (key,)
        key_text = "|".join(_cell_text(k) for k in key_tuple)
        elements = [f"{prefix}{_cell_text(v)}{suffix}" for v in group[value_column]]
        merged = delimiter.join(elements)
        text = f"{key_text}{connector}{merged}" if connector else merged
        rows.append({"键": key_text, "合并结果": text})
    return pd.DataFrame(rows, columns=["键", "合并结果"])


def column_to_row(df, columns, delimiter=",", connector=None, prefix="", suffix="",
                  text_mark="none"):
    """列转行（逐行模式）：每一行的所选字段拼接为一条文本。

    connector 不为 None 时，每个值前加入 "字段名 + connector"；
    text_mark 可选 none / single(单引号) / double(双引号)，标记作用于每个取值。
    返回包含 "行文本" 列的 DataFrame。
    """
    if isinstance(columns, str):
        columns = [columns]
    columns = list(columns)
    if not columns:
        raise ValueError("请至少选择一个字段。")
    _check_columns(df, columns)
    if text_mark not in TEXT_MARK_CHARS:
        raise ValueError(f"不支持的文本标记方式：{text_mark}")
    quote = TEXT_MARK_CHARS[text_mark]
    lines = []
    for _, row in df[columns].iterrows():
        pieces = []
        for column in columns:
            value = _cell_text(row[column])
            body = f"{prefix}{value}{suffix}"
            marked = f"{quote}{body}{quote}" if quote else body
            pieces.append(marked if connector is None else f"{column}{connector}{marked}")
        lines.append(delimiter.join(pieces))
    return pd.DataFrame({"行文本": lines}, columns=["行文本"])

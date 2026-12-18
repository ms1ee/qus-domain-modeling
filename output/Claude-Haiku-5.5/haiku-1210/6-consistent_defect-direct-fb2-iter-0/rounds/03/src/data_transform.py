"""行列转换模块：行转列（聚合）与列转行（逐行合并）。"""

import pandas as pd

from .data_formatter import key_text

QUOTE_MARKS = {"none": "", "single": "'", "double": '"'}


def _check_columns(df, columns):
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise KeyError("字段不存在：" + ", ".join(str(c) for c in missing))


def _join(elements, delimiter, connector):
    """元素之间依次插入连接符与分隔符。"""
    return (connector + delimiter).join(elements)


def rows_to_columns(df, key_column, value_column, delimiter=",", connector="", prefix="", suffix=""):
    """行转列：按关键字段分组，将对应的值合并为一个单元格。

    返回包含 [key_column, value_column] 两列的新 DataFrame。
    """
    _check_columns(df, [key_column, value_column])
    if key_column == value_column:
        raise ValueError("聚合关键字段与值字段不能相同")
    if not delimiter:
        raise ValueError("分隔符不能为空")

    def _aggregate(values):
        items = [f"{prefix}{key_text(v)}{suffix}" for v in values.dropna()]
        return _join(items, delimiter, connector)

    grouped = df.groupby(key_column, sort=False, dropna=False)[value_column].agg(_aggregate)
    return grouped.reset_index()


def columns_to_rows(df, columns, text_mark="none", connector="", prefix="", suffix=""):
    """列转行：逐行将所选字段合并为一个字符串，分隔符固定为英文逗号。

    文本型字段可按 text_mark 加单引号或双引号；数值与日期不加标记。
    返回仅包含 '组合结果' 一列的新 DataFrame。
    """
    _check_columns(df, columns)
    if not columns:
        raise ValueError("请至少选择一个字段")
    if text_mark not in QUOTE_MARKS:
        raise ValueError("文本标记模式无效")
    mark = QUOTE_MARKS[text_mark]

    lines = []
    for record in df[columns].itertuples(index=False, name=None):
        items = []
        for value in record:
            if pd.isna(value):
                items.append("")
                continue
            body = key_text(value)
            if mark and isinstance(value, str):
                body = f"{mark}{body}{mark}"
            items.append(f"{prefix}{body}{suffix}")
        lines.append(_join(items, ",", connector))
    return pd.DataFrame({"组合结果": lines})

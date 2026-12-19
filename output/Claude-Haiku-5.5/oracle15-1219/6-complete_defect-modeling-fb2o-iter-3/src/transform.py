"""Row-column transformation module."""

import pandas as pd

TEXT_MARKING_MODES = {"single": "'", "double": '"', "none": ""}


def _require_fields(df, fields):
    for field in fields:
        if field not in df.columns:
            raise ValueError(f"字段不存在：{field}")


def row_to_column(df, key_field, value_field, delimiter=",", connector=":",
                  prefix="", suffix="") -> pd.DataFrame:
    """Row-to-column conversion: rows sharing the same key are aggregated into one row.

    Output columns: key field, aggregated value field (values joined by delimiter,
    each wrapped with prefix/suffix), and "组合结果" (key + connector + aggregated text).
    """
    _require_fields(df, [key_field, value_field])
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    rows = []
    for key, group in df.groupby(key_field, sort=False, dropna=False):
        values = [f"{prefix}{v}{suffix}" for v in group[value_field] if pd.notna(v)]
        text = delimiter.join(values)
        rows.append({
            key_field: key,
            value_field: text,
            "组合结果": f"{key}{connector}{text}",
        })
    return pd.DataFrame(rows, columns=[key_field, value_field, "组合结果"])


def column_to_row(df, columns, delimiter=",", connector="=", prefix="", suffix="",
                  text_marking="none") -> pd.DataFrame:
    """Column-to-row conversion (row-by-row mode).

    Every record becomes one text line made of "prefix + column + connector +
    marked value + suffix" items joined by delimiter. text_marking is one of
    single (single quote), double (double quote) or none.
    """
    if not columns:
        raise ValueError("请至少选择一个转换字段。")
    _require_fields(df, columns)
    if text_marking not in TEXT_MARKING_MODES:
        raise ValueError("文本标记方式仅支持 single / double / none。")
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    mark = TEXT_MARKING_MODES[text_marking]
    lines = []
    for _, row in df[columns].iterrows():
        items = []
        for column in columns:
            value = row[column]
            if pd.isna(value):
                continue
            items.append(f"{prefix}{column}{connector}{mark}{value}{mark}{suffix}")
        lines.append(delimiter.join(items))
    return pd.DataFrame({"转换结果": lines})

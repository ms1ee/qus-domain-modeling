"""Dataset splitting by field values and export to independent Excel files."""
from __future__ import annotations

import os

from src import data_io
from src import data_processor as dp


def split_by_field(df, column):
    """Split df by the values of column.

    Returns dict {legal_name: sub_DataFrame}; legal_name is a valid, unique
    Excel worksheet name derived from the field value."""
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在")
    result = {}
    used = set()
    for value, group in df.groupby(column, sort=False, dropna=False):
        name = data_io.sanitize_sheet_name(value, used)
        result[name] = group.reset_index(drop=True)
    return result


def export_split(df, column, out_dir, rules=None):
    """Split df by column and export each part to <out_dir>/<name>.xlsx.

    rules: optional list of formatting rule dicts applied before export.
    Returns the list of written file paths."""
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在")
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for name, subset in split_by_field(df, column).items():
        frame = subset
        if rules:
            for rule in rules:
                frame = dp.apply_format_rule(frame, rule)
        path = os.path.join(out_dir, f"{name}.xlsx")
        data_io.save_workbook({name: frame}, path)
        paths.append(os.path.abspath(path))
    return paths

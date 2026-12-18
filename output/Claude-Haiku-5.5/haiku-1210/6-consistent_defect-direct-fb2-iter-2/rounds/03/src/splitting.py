"""Dataset splitting by field values and export to Excel / CSV."""

import codecs
import os
import re

import pandas as pd

from src import data_processor as dp

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILE_CHARS = re.compile(r'[\\/*?:"<>|\x00-\x1f]')
MAX_SHEET_LEN = 31


def split_by_column(df, column):
    """Split df by the distinct values of `column`. Returns {value_as_text: DataFrame}."""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")
    groups = {}
    for value, sub in df.groupby(column, sort=False, dropna=True):
        key = str(value)
        if key in groups:
            n = 2
            while f"{key}_{n}" in groups:
                n += 1
            key = f"{key}_{n}"
        groups[key] = sub.copy()
    if not groups:
        raise ValueError("拆分字段没有有效取值")
    return groups


def sanitize_sheet_names(names):
    """Map each original name to a legal, unique Excel worksheet name.

    Illegal characters (\\ / * ? : [ ]) are replaced by '_', names are limited to
    31 characters and duplicates receive numeric suffixes.
    """
    result = {}
    used = set()
    for name in names:
        base = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
        base = base[:MAX_SHEET_LEN] or "Sheet"
        candidate = base
        n = 1
        while candidate.lower() in used:
            suffix = f"_{n}"
            candidate = base[:MAX_SHEET_LEN - len(suffix)] + suffix
            n += 1
        used.add(candidate.lower())
        result[name] = candidate
    return result


def export_split_excel(groups, path, rules=None):
    """Write each group to its own worksheet of an Excel file.

    rules: optional formatting rules (see data_processor.apply_format_rules).
    Returns {original_name: worksheet_name}.
    """
    if not groups:
        raise ValueError("没有可导出的数据")
    names = sanitize_sheet_names(list(groups.keys()))
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for original, df in groups.items():
            out = dp.apply_format_rules(df, rules) if rules else df
            out.to_excel(writer, sheet_name=names[original], index=False)
    return names


def export_split_csv(groups, out_dir, delimiter, encoding, rules=None):
    """Write each group to a separate CSV file inside out_dir. Returns list of file paths."""
    if not groups:
        raise ValueError("没有可导出的数据")
    if not delimiter:
        raise ValueError("分隔符不能为空")
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    os.makedirs(out_dir, exist_ok=True)
    used = set()
    written = []
    for key, df in groups.items():
        base = INVALID_FILE_CHARS.sub("_", str(key)).strip() or "group"
        name = base
        n = 1
        while name.lower() in used:
            n += 1
            name = f"{base}_{n}"
        used.add(name.lower())
        out = dp.apply_format_rules(df, rules) if rules else df
        path = os.path.join(out_dir, f"{name}.csv")
        out.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        written.append(path)
    return written

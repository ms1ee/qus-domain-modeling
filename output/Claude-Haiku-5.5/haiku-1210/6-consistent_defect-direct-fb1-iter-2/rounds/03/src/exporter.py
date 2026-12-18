"""Dataset splitting and export to Excel and CSV."""

import codecs
import os
import re

import pandas as pd

INVALID_SHEET_CHARS = re.compile(r"[\\/?*\[\]:]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')
MAX_SHEET_NAME_LENGTH = 31
EMPTY_LABEL = "空值"


def _check_encoding(encoding):
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码: {encoding}") from exc


def legal_sheet_name(value, used):
    """Convert a value into a legal, unique Excel worksheet name."""
    name = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = "Sheet"
    name = name[:MAX_SHEET_NAME_LENGTH]
    base = name
    candidate = name
    index = 1
    while candidate.lower() in used:
        suffix = f"_{index}"
        candidate = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate.lower())
    return candidate


def split_by_field(df, field):
    """Split the dataset by the values of a field. Returns dict label -> DataFrame."""
    if field not in df.columns:
        raise ValueError(f"字段 '{field}' 不存在")
    parts = {}
    for value, part in df.groupby(field, dropna=False, sort=True):
        label = EMPTY_LABEL if pd.isna(value) else str(value)
        base = label
        index = 1
        while label in parts:
            label = f"{base}_{index}"
            index += 1
        parts[label] = part.copy()
    if not parts:
        raise ValueError("拆分后没有任何数据")
    return parts


def export_split_excel(parts, path):
    """Export each part as an independent worksheet of one Excel file.

    Returns dict sheet_name -> original value label.
    """
    if not parts:
        raise ValueError("没有可导出的数据")
    used = set()
    mapping = {}
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for label, part in parts.items():
            sheet = legal_sheet_name(label, used)
            part.to_excel(writer, sheet_name=sheet, index=False)
            mapping[sheet] = label
    return mapping


def export_csv(df, path, delimiter=",", encoding="utf-8-sig"):
    """Export a DataFrame to a CSV file with the given delimiter and encoding."""
    if not delimiter:
        raise ValueError("分隔符不能为空")
    _check_encoding(encoding)
    directory = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(directory):
        raise ValueError("输出目录不存在")
    df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    return path


def export_split_csv(parts, directory, delimiter=",", encoding="utf-8-sig"):
    """Batch export each part to its own CSV file in directory. Returns list of paths."""
    if not parts:
        raise ValueError("没有可导出的数据")
    _check_encoding(encoding)
    if not os.path.isdir(directory):
        raise ValueError("输出目录不存在")
    paths = []
    used = set()
    for label, part in parts.items():
        base = INVALID_FILE_CHARS.sub("_", str(label)).strip() or "data"
        name = base
        index = 1
        while name.lower() in used:
            name = f"{base}_{index}"
            index += 1
        used.add(name.lower())
        path = os.path.join(directory, f"{name}.csv")
        export_csv(part, path, delimiter, encoding)
        paths.append(path)
    return paths

"""Rule-based data splitting and export to Excel / CSV."""
import codecs
import os
import re

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
INVALID_NAME_CHARS = re.compile(r'[\\/:*?"<>|\[\]]')


def sanitize_name(value, used=None, max_length=MAX_SHEET_NAME_LENGTH):
    """Turn a field value into a legal Excel sheet / file name, unique within `used`."""
    name = INVALID_NAME_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = "Sheet"
    name = name[:max_length]
    if used is None:
        return name
    taken = {n.lower() for n in used}
    candidate = name
    index = 1
    while candidate.lower() in taken:
        suffix = f"_{index}"
        candidate = name[:max_length - len(suffix)] + suffix
        index += 1
    return candidate


def validate_encoding(encoding):
    """Raise ValueError if the encoding name is unknown."""
    try:
        codecs.lookup(encoding)
    except LookupError:
        raise ValueError(f"不支持的编码：{encoding}")
    return encoding


def split_by_field(df, field):
    """Split df by the distinct values of field. Returns {value text: DataFrame}."""
    if field not in df.columns:
        raise ValueError(f"拆分字段 '{field}' 不存在。")
    groups = {}
    for key, group in df.groupby(field, dropna=True, sort=True):
        groups[str(key)] = group.reset_index(drop=True)
    if not groups:
        raise ValueError("拆分字段没有有效取值。")
    return groups


def _apply_formatter(formatter, df):
    return formatter(df) if formatter is not None else df


def export_split_excel(groups, output_dir, formatter=None):
    """Write each group to an independent Excel file; the worksheet is named by the field value."""
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    used_stems = []
    for value, df in groups.items():
        stem = sanitize_name(value, used_stems, 100)
        used_stems.append(stem)
        sheet = sanitize_name(value)
        path = os.path.join(output_dir, f"{stem}.xlsx")
        data = _apply_formatter(formatter, df)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_split_workbook(groups, path, formatter=None):
    """Write all groups into one workbook, one worksheet per field value."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    used_sheets = []
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for value, df in groups.items():
            sheet = sanitize_name(value, used_sheets)
            used_sheets.append(sheet)
            _apply_formatter(formatter, df).to_excel(writer, sheet_name=sheet, index=False)
    return path


def export_csv_groups(groups, output_dir, delimiter=",", encoding="utf-8-sig", formatter=None):
    """Batch export each group as a CSV file."""
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    validate_encoding(encoding)
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    used_stems = []
    for value, df in groups.items():
        stem = sanitize_name(value, used_stems, 100)
        used_stems.append(stem)
        path = os.path.join(output_dir, f"{stem}.csv")
        _apply_formatter(formatter, df).to_csv(path, sep=delimiter, encoding=encoding, index=False)
        paths.append(path)
    return paths

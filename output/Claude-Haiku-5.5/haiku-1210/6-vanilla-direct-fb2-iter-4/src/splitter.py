"""Dataset splitting by field values and export to Excel / CSV files."""

import codecs
import os
import re

import pandas as pd

SHEET_INVALID_PATTERN = re.compile(r"[\\/*?:\[\]]")
FILE_INVALID_PATTERN = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
SHEET_MAX_LEN = 31
FILE_MAX_LEN = 100


def _clean_name(value, pattern, max_len, fallback):
    name = pattern.sub("_", str(value)).strip().strip("'")
    if not name:
        name = fallback
    return name[:max_len]


def make_unique_names(values, pattern, max_len, fallback):
    """Convert values into legal, unique names (case-insensitive uniqueness)."""
    used = set()
    result = []
    for value in values:
        base = _clean_name(value, pattern, max_len, fallback)
        candidate = base
        index = 1
        while candidate.lower() in used:
            suffix = f"_{index}"
            candidate = base[: max_len - len(suffix)] + suffix
            index += 1
        used.add(candidate.lower())
        result.append(candidate)
    return result


def make_sheet_names(values):
    """Legal Excel worksheet names derived from field values."""
    return make_unique_names(values, SHEET_INVALID_PATTERN, SHEET_MAX_LEN, "Sheet")


def make_file_names(values):
    """Legal file names derived from field values."""
    return make_unique_names(values, FILE_INVALID_PATTERN, FILE_MAX_LEN, "group")


def split_by_column(df, column):
    """Split df into {value_as_str: sub_dataframe}; missing values are excluded."""
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame 类型")
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    groups = {}
    valid = df.dropna(subset=[column])
    for key, sub in valid.groupby(column, sort=False):
        groups[str(key)] = sub.copy()
    return groups


def validate_csv_options(delimiter, encoding):
    if not isinstance(delimiter, str) or len(delimiter) != 1:
        raise ValueError("分隔符必须是单个字符")
    try:
        codecs.lookup(encoding)
    except LookupError:
        raise ValueError(f"不支持的编码：{encoding}")


def export_split_excel(groups, out_dir, transform=None):
    """Export each group as an independent Excel file.

    The worksheet name and the file name are derived from the split value.
    Returns the list of written file paths.
    """
    os.makedirs(out_dir, exist_ok=True)
    keys = list(groups.keys())
    sheet_names = make_sheet_names(keys)
    file_names = make_file_names(keys)
    written = []
    for key, sheet, fname in zip(keys, sheet_names, file_names):
        frame = groups[key]
        if transform is not None:
            frame = transform(frame)
        path = os.path.join(out_dir, fname + ".xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            frame.to_excel(writer, sheet_name=sheet, index=False)
        written.append(path)
    return written


def export_split_csv(groups, out_dir, delimiter=",", encoding="utf-8-sig", transform=None):
    """Batch export each group to a CSV file. Returns the list of written file paths."""
    validate_csv_options(delimiter, encoding)
    os.makedirs(out_dir, exist_ok=True)
    keys = list(groups.keys())
    file_names = make_file_names(keys)
    written = []
    for key, fname in zip(keys, file_names):
        frame = groups[key]
        if transform is not None:
            frame = transform(frame)
        path = os.path.join(out_dir, fname + ".csv")
        frame.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        written.append(path)
    return written


def export_dataframe_csv(df, path, delimiter=",", encoding="utf-8-sig"):
    """Export a whole DataFrame to a single CSV file."""
    validate_csv_options(delimiter, encoding)
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    return path

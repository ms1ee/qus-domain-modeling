"""Export helpers: rule-based splitting, Excel and CSV output."""
import codecs
import os
import re

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')
RESERVED_SHEET_NAMES = {"history"}
EMPTY_LABEL = "空值"


def safe_filename(text):
    cleaned = INVALID_FILE_CHARS.sub("_", str(text)).strip()
    return cleaned or "output"


def sanitize_sheet_name(value, used_names):
    """Make a legal, unique Excel worksheet name from value.

    used_names is a list of names already assigned; the new name is appended to it.
    """
    text = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not text:
        text = "Sheet"
    if text.lower() in RESERVED_SHEET_NAMES:
        text = f"{text}_"
    text = text[:MAX_SHEET_NAME_LENGTH]
    lowered = {name.lower() for name in used_names}
    candidate = text
    index = 1
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used_names.append(candidate)
    return candidate


def split_by_field(df, column):
    """Split df by the values of a categorical field.

    Returns an ordered dict: legal worksheet name -> DataFrame partition.
    """
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在")
    labels = df[column].map(lambda v: EMPTY_LABEL if pd.isna(v) else str(v))
    used = []
    partitions = {}
    for label, group in df.groupby(labels, sort=False):
        name = sanitize_sheet_name(label, used)
        partitions[name] = group.reset_index(drop=True)
    if not partitions:
        raise ValueError("数据为空，无法拆分")
    return partitions


def export_partitions_excel(partitions, output_dir, base_name, mode="single"):
    """Export partitions to Excel.

    mode 'single': one workbook, one worksheet per partition.
    mode 'separate': one independent Excel file per partition.
    Returns (list of file paths, list of {sheetName, rowCount}).
    """
    if not partitions:
        raise ValueError("没有可导出的数据")
    os.makedirs(output_dir, exist_ok=True)
    info = [{"sheetName": name, "rowCount": int(len(df))} for name, df in partitions.items()]
    paths = []
    if mode == "single":
        path = os.path.join(output_dir, f"{safe_filename(base_name)}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for name, df in partitions.items():
                df.to_excel(writer, sheet_name=name, index=False)
        paths.append(path)
    elif mode == "separate":
        for name, df in partitions.items():
            path = os.path.join(output_dir, f"{safe_filename(base_name)}_{safe_filename(name)}.xlsx")
            with pd.ExcelWriter(path, engine="openpyxl") as writer:
                df.to_excel(writer, sheet_name=name, index=False)
            paths.append(path)
    else:
        raise ValueError(f"不支持的导出模式: {mode}")
    return paths, info


def validate_encoding(encoding):
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码: {encoding}") from exc
    return encoding


def export_csv(df, path, delimiter=",", encoding="utf-8-sig"):
    validate_encoding(encoding)
    if not delimiter:
        raise ValueError("分隔符不能为空")
    df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    return path


def batch_export_csv(sheets, output_dir, delimiter=",", encoding="utf-8-sig"):
    """Export each DataFrame in sheets (name -> DataFrame) to a CSV file. Returns paths."""
    validate_encoding(encoding)
    if not delimiter:
        raise ValueError("分隔符不能为空")
    if not sheets:
        raise ValueError("没有可导出的工作表")
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for name, df in sheets.items():
        path = os.path.join(output_dir, f"{safe_filename(name)}.csv")
        export_csv(df, path, delimiter, encoding)
        paths.append(path)
    return paths

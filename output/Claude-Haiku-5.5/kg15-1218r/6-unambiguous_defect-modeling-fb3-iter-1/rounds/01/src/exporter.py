"""Dataset splitting by field values and export to Excel and CSV."""
import os
import re
from dataclasses import dataclass

import pandas as pd

from data_processor import apply_formatting_rules

INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\[\]\r\n\t]')
MAX_SHEET_LEN = 31
MAX_FILE_STEM_LEN = 80
CSV_ENCODINGS = ("utf-8-sig", "utf-8", "gbk")
CSV_SEPARATORS = {"comma": ",", "semicolon": ";", "tab": "\t"}


@dataclass
class OutputFile:
    filePath: str
    sheetName: str


def _unique_name(candidate: str, used: set, max_len: int) -> str:
    base = candidate[:max_len] or "未命名"
    name = base
    n = 2
    lowered = {u.lower() for u in used}
    while name.lower() in lowered:
        suffix = f"_{n}"
        name = base[:max_len - len(suffix)] + suffix
        n += 1
    used.add(name)
    return name


def sanitize_sheet_name(label, used: set) -> str:
    """Make a legal, unique Excel worksheet name (max 31 chars, no []:*?/\\)."""
    text = INVALID_SHEET_CHARS.sub("_", str(label)).strip().strip("'")
    return _unique_name(text, used, MAX_SHEET_LEN)


def sanitize_file_name(label: str, used: set) -> str:
    text = INVALID_FILE_CHARS.sub("_", str(label)).strip()
    return _unique_name(text, used, MAX_FILE_STEM_LEN)


def split_by_field(df: pd.DataFrame, field) -> dict:
    """Split the data by distinct values of field. Missing values are grouped as '空值'."""
    if field not in df.columns:
        raise ValueError(f"字段 '{field}' 不存在。")
    labels = df[field].map(lambda v: "空值" if pd.isna(v) else str(v))
    groups = {}
    for label, sub in df.groupby(labels, sort=False):
        groups[str(label)] = sub.reset_index(drop=True)
    return groups


def export_split_excel(df: pd.DataFrame, field, output_dir: str, rules=None) -> list:
    """Write one independent Excel file per distinct value of field.
    Each value is used as the worksheet name (sanitised) and the file name."""
    os.makedirs(output_dir, exist_ok=True)
    data = apply_formatting_rules(df, rules) if rules else df
    groups = split_by_field(data, field)
    used_sheets = set()
    used_files = set()
    outputs = []
    for label, sub in groups.items():
        sheet = sanitize_sheet_name(label, used_sheets)
        filename = sanitize_file_name(label, used_files) + ".xlsx"
        path = os.path.join(output_dir, filename)
        sub.to_excel(path, sheet_name=sheet, index=False, engine="openpyxl")
        outputs.append(OutputFile(os.path.abspath(path), sheet))
    return outputs


def export_csv_batch(datasets: dict, output_dir: str, separator: str = "comma",
                     encoding: str = "utf-8-sig", rules=None, split_field=None) -> list:
    """Export one or more datasets to CSV files with the given format options."""
    if separator in CSV_SEPARATORS:
        sep = CSV_SEPARATORS[separator]
    elif separator in CSV_SEPARATORS.values():
        sep = separator
    else:
        raise ValueError("CSV分隔符无效，可选：comma、semicolon、tab。")
    if encoding not in CSV_ENCODINGS:
        raise ValueError("CSV编码无效，可选：utf-8-sig、utf-8、gbk。")
    os.makedirs(output_dir, exist_ok=True)

    outputs = []
    used = set()
    for name, df in datasets.items():
        data = apply_formatting_rules(df, rules) if rules else df
        if split_field and split_field in data.columns:
            groups = split_by_field(data, split_field)
        else:
            groups = {None: data}
        for label, sub in groups.items():
            stem = str(name) if label is None else f"{name}_{label}"
            filename = sanitize_file_name(stem, used) + ".csv"
            path = os.path.join(output_dir, filename)
            sub.to_csv(path, sep=sep, index=False, encoding=encoding)
            outputs.append(OutputFile(os.path.abspath(path), ""))
    return outputs

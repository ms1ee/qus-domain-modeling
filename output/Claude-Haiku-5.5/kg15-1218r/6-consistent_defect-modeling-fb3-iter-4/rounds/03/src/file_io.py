"""File input/output helpers for Excel and CSV files."""

import codecs
import os
import re
from dataclasses import dataclass, field
from typing import List

import pandas as pd

ENGINES = {".xlsx": "openpyxl", ".xls": "xlrd"}
INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')
MAX_SHEET_NAME_LENGTH = 31


@dataclass
class Workbook:
    file_path: str
    format: str
    sheet_count: int
    sheet_names: List[str] = field(default_factory=list)


def _extension_and_engine(file_path):
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in ENGINES:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return ext, ENGINES[ext]


def load_workbook(file_path):
    """Open an Excel workbook and identify its worksheets."""
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"文件不存在：{file_path}")
    ext, engine = _extension_and_engine(file_path)
    try:
        excel = pd.ExcelFile(file_path, engine=engine)
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要安装 xlrd 库，或请将文件另存为 .xlsx 格式。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取 Excel 文件：{exc}") from exc
    try:
        names = list(excel.sheet_names)
    finally:
        excel.close()
    if not names:
        raise ValueError("该工作簿中没有工作表。")
    return Workbook(file_path=file_path, format=ext[1:].upper(),
                    sheet_count=len(names), sheet_names=names)


def read_worksheet(workbook, sheet_name):
    """Read one worksheet of a workbook into a DataFrame."""
    if sheet_name not in workbook.sheet_names:
        raise ValueError(f"工作表不存在：{sheet_name}")
    _, engine = _extension_and_engine(workbook.file_path)
    try:
        return pd.read_excel(workbook.file_path, sheet_name=sheet_name, engine=engine)
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要安装 xlrd 库，或请将文件另存为 .xlsx 格式。") from exc


def read_result(file_path):
    """Read a previously saved result file (.xlsx or .csv)."""
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"结果文件不存在：{file_path}")
    if file_path.lower().endswith(".csv"):
        return pd.read_csv(file_path, encoding="utf-8-sig")
    return pd.read_excel(file_path, sheet_name=0, engine="openpyxl")


def is_legal_sheet_name(name):
    """Check whether a value can be used directly as an Excel worksheet name."""
    text = str(name)
    return (
        bool(text)
        and len(text) <= MAX_SHEET_NAME_LENGTH
        and not INVALID_SHEET_CHARS.search(text)
        and not text.startswith("'")
        and not text.endswith("'")
    )


def sanitize_sheet_name(name, used=()):
    """Turn a value into a legal, unique worksheet name."""
    cleaned = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not cleaned:
        cleaned = "Sheet"
    cleaned = cleaned[:MAX_SHEET_NAME_LENGTH]
    used_lower = {u.lower() for u in used}
    base = cleaned
    index = 1
    while cleaned.lower() in used_lower:
        suffix = f"_{index}"
        cleaned = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return cleaned


def export_excel(sheets, file_path):
    """Write each DataFrame to its own worksheet.

    Returns {original_name: actual_sheet_name}.
    """
    if not sheets:
        raise ValueError("没有可导出的数据。")
    directory = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(directory, exist_ok=True)
    mapping = {}
    used = []
    with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
        for original, df in sheets.items():
            sheet_name = sanitize_sheet_name(original, used)
            used.append(sheet_name)
            df.to_excel(writer, sheet_name=sheet_name, index=False)
            mapping[str(original)] = sheet_name
    return mapping


def validate_encoding(name):
    try:
        codecs.lookup(name)
        return True
    except LookupError:
        return False


def export_csv_file(df, file_path, delimiter=",", encoding="utf-8-sig"):
    directory = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(directory, exist_ok=True)
    df.to_csv(file_path, sep=delimiter, index=False, encoding=encoding)
    return file_path


def export_csv_batch(groups, directory, delimiter=",", encoding="utf-8-sig"):
    """Write each DataFrame of groups to a separate CSV file. Returns the file paths."""
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(directory, exist_ok=True)
    paths = []
    used = set()
    for original, df in groups.items():
        base = INVALID_FILE_CHARS.sub("_", str(original)).strip("_") or "data"
        name = base
        index = 1
        while name.lower() in used:
            name = f"{base}_{index}"
            index += 1
        used.add(name.lower())
        path = os.path.join(directory, f"{name}.csv")
        paths.append(export_csv_file(df, path, delimiter, encoding))
    return paths

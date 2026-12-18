"""File input/output helpers for Excel, CSV, text and JSON files."""
import json
import os
import re

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


def check_file_format(path):
    """Return the file format (xlsx/xls) or raise ValueError."""
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")
    return ext.lstrip(".")


def ensure_dir(path):
    if path:
        os.makedirs(path, exist_ok=True)


def list_sheet_names(path):
    """Return the worksheet names of an Excel file."""
    check_file_format(path)
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise ValueError(f"缺少读取依赖库：{exc}") from exc
    except Exception as exc:
        raise ValueError(f"无法打开文件：{exc}") from exc


def load_sheets(path, names):
    """Read the given worksheets and return {name: DataFrame}."""
    names = list(names)
    if not names:
        raise ValueError("未选择任何工作表")
    try:
        data = pd.read_excel(path, sheet_name=names)
    except ImportError as exc:
        raise ValueError(f"缺少读取依赖库：{exc}") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表失败：{exc}") from exc
    return {name: data[name] for name in names}


def sanitize_sheet_name(name, used=()):
    """Make a legal (<=31 chars, no []:*?/\\ ) and unique worksheet name."""
    text = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    text = text[:31] or "Sheet"
    taken = {item.lower() for item in used}
    candidate, index = text, 1
    while candidate.lower() in taken:
        suffix = f"_{index}"
        candidate = text[:31 - len(suffix)] + suffix
        index += 1
    return candidate


def export_excel(frames, path):
    """Write each DataFrame as a worksheet of one Excel file.

    Returns a dict mapping original names to the sheet names actually used.
    """
    if not frames:
        raise ValueError("没有可导出的数据")
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    used = []
    mapping = {}
    try:
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for name, df in frames.items():
                sheet = sanitize_sheet_name(name, used)
                used.append(sheet)
                mapping[name] = sheet
                df.to_excel(writer, sheet_name=sheet, index=False)
    except OSError as exc:
        raise ValueError(f"写入文件失败：{exc}") from exc
    except Exception as exc:
        raise ValueError(f"导出Excel失败：{exc}") from exc
    return mapping


def export_csv(df, path, delimiter, encoding):
    """Export a DataFrame to a CSV file with the given delimiter and encoding."""
    try:
        ensure_dir(os.path.dirname(os.path.abspath(path)))
        df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    except UnicodeEncodeError as exc:
        raise ValueError(f"编码 {encoding} 无法表示数据中的部分字符") from exc
    except OSError as exc:
        raise ValueError(f"写入文件失败：{exc}") from exc


def write_text(path, content):
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
    except OSError as exc:
        raise ValueError(f"写入文件失败：{exc}") from exc


def write_json(path, data):
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
    except OSError as exc:
        raise ValueError(f"写入文件失败：{exc}") from exc


def read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"读取历史记录失败：{exc}") from exc
    if not isinstance(data, list):
        raise ValueError("历史记录文件格式错误，应为列表")
    return data


def safe_filename(text):
    cleaned = _INVALID_FILE_CHARS.sub("_", str(text)).strip("_")[:60]
    return cleaned or "unnamed"

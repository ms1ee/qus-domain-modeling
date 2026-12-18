"""Excel / CSV input-output helpers and field metadata."""

from __future__ import annotations

import os
import re
from typing import Dict, Iterable, List

import pandas as pd

from analysis import get_field_kind

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
KIND_LABELS = {
    "numerical": "数值",
    "categorical": "数值(分类)",
    "text": "文本",
    "date": "日期",
}
INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
MAX_SHEET_NAME_LENGTH = 31


def validate_excel_file(path: str) -> str:
    """Validate an input path and return the cleaned path."""
    cleaned = path.strip().strip('"').strip("'")
    if not cleaned:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(cleaned):
        raise ValueError(f"文件不存在: {cleaned}")
    if os.path.splitext(cleaned)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return cleaned


def sanitize_sheet_name(name: str, used: Iterable[str] = ()) -> str:
    """Return a legal, unique Excel worksheet name derived from name."""
    cleaned = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'").strip()
    if not cleaned:
        cleaned = "Sheet"
    if cleaned.lower() == "history":
        cleaned = "History_"
    cleaned = cleaned[:MAX_SHEET_NAME_LENGTH]
    taken = {item.lower() for item in used}
    candidate = cleaned
    index = 1
    while candidate.lower() in taken:
        suffix = f"_{index}"
        candidate = cleaned[: MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def _ensure_parent_dir(path: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def list_sheet_names(path: str) -> List[str]:
    """Return the worksheet names of an Excel file."""
    try:
        with pd.ExcelFile(path) as workbook:
            return [str(name) for name in workbook.sheet_names]
    except ImportError as exc:
        raise ValueError("缺少读取该格式所需的解析库（读取 .xls 需要 xlrd）。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取 Excel 文件: {exc}") from exc


def read_sheets(path: str, sheet_names: Iterable[str]) -> Dict[str, pd.DataFrame]:
    """Read the given worksheets; returns an ordered dict name -> DataFrame."""
    names = list(sheet_names)
    if not names:
        raise ValueError("请至少选择一个工作表。")
    try:
        frames = pd.read_excel(path, sheet_name=names)
    except ImportError as exc:
        raise ValueError("缺少读取该格式所需的解析库（读取 .xls 需要 xlrd）。") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表失败: {exc}") from exc
    return {name: frames[name] for name in names}


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Field names, data types, categorical flag and missing value proportion."""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        kind = get_field_kind(series)
        missing_ratio = float(series.isna().sum()) / total if total else 0.0
        rows.append(
            {
                "字段名": str(column),
                "数据类型": KIND_LABELS[kind],
                "是否分类字段": "是" if kind == "categorical" else "否",
                "缺失比例": f"{missing_ratio:.2%}",
                "唯一值数量": int(series.nunique(dropna=True)),
                "存储类型": str(series.dtype),
            }
        )
    return pd.DataFrame(rows)


def export_excel(frames: Dict[str, pd.DataFrame], path: str) -> str:
    """Write one or more DataFrames to an .xlsx workbook (one sheet each)."""
    if not frames:
        raise ValueError("没有可导出的数据。")
    _ensure_parent_dir(path)
    used: List[str] = []
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, frame in frames.items():
            sheet = sanitize_sheet_name(name, used)
            used.append(sheet)
            frame.to_excel(writer, sheet_name=sheet, index=False)
    return path


def export_csv(frame: pd.DataFrame, path: str, delimiter: str = ",", encoding: str = "utf-8-sig") -> str:
    """Write a DataFrame to a CSV file with the given delimiter and encoding."""
    _ensure_parent_dir(path)
    frame.to_csv(path, sep=delimiter, encoding=encoding, index=False)
    return path

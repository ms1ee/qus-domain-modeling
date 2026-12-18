"""Rule-based dataset splitting and export."""

from __future__ import annotations

import os
import re
from typing import Callable, Dict, List, Optional

import pandas as pd

import data_io
from analysis import check_column

INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|]')
Formatter = Callable[[pd.DataFrame], pd.DataFrame]


def _value_text(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _safe_filename(name: str) -> str:
    cleaned = INVALID_FILENAME_CHARS.sub("_", str(name)).strip()
    return cleaned or "output"


def _apply_formatter(parts: Dict[str, pd.DataFrame], formatter: Optional[Formatter]) -> Dict[str, pd.DataFrame]:
    if formatter is None:
        return dict(parts)
    return {name: formatter(frame) for name, frame in parts.items()}


def split_by_field(df: pd.DataFrame, column: str) -> Dict[str, pd.DataFrame]:
    """Split df by the distinct values of column.

    Returns an ordered dict whose keys are legal, unique Excel worksheet names
    derived from the field values.
    """
    check_column(df, column)
    valid = df[df[column].notna()]
    if valid.empty:
        raise ValueError("拆分字段没有有效值。")
    parts: Dict[str, pd.DataFrame] = {}
    for value, group in valid.groupby(column, sort=False):
        name = data_io.sanitize_sheet_name(_value_text(value), list(parts.keys()))
        parts[name] = group.reset_index(drop=True)
    return parts


def export_split_excel(
    parts: Dict[str, pd.DataFrame],
    path: str,
    formatter: Optional[Formatter] = None,
    separate_files: bool = False,
) -> List[str]:
    """Export split parts to Excel.

    separate_files=False: one workbook at path, one worksheet per part.
    separate_files=True: path is a directory, one Excel file per part.
    Returns the list of written file paths.
    """
    if not parts:
        raise ValueError("没有可导出的拆分结果。")
    frames = _apply_formatter(parts, formatter)
    if separate_files:
        os.makedirs(path, exist_ok=True)
        written = []
        for name, frame in frames.items():
            target = os.path.join(path, _safe_filename(name) + ".xlsx")
            data_io.export_excel({name: frame}, target)
            written.append(target)
        return written
    data_io.export_excel(frames, path)
    return [path]


def export_split_csv(
    parts: Dict[str, pd.DataFrame],
    out_dir: str,
    delimiter: str,
    encoding: str,
    formatter: Optional[Formatter] = None,
) -> List[str]:
    """Batch export each part to its own CSV file inside out_dir."""
    if not parts:
        raise ValueError("没有可导出的数据。")
    os.makedirs(out_dir, exist_ok=True)
    frames = _apply_formatter(parts, formatter)
    written = []
    for name, frame in frames.items():
        target = os.path.join(out_dir, _safe_filename(name) + ".csv")
        data_io.export_csv(frame, target, delimiter, encoding)
        written.append(target)
    return written

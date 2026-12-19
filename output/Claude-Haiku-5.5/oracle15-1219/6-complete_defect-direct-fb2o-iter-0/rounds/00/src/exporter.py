"""Dataset splitting by a categorical field and Excel export."""

import os
import re

import pandas as pd

MAX_SHEET_LEN = 31
_INVALID_CHARS = re.compile(r'[\\/:*?"<>|\[\]]')


def legal_name(value, max_len: int = MAX_SHEET_LEN) -> str:
    """Convert a field value into a legal Excel sheet / file name."""
    text = _INVALID_CHARS.sub("_", str(value)).strip().strip("'").strip()
    if not text:
        text = "空值"
    return text[:max_len]


def unique_name(name: str, used, max_len: int = MAX_SHEET_LEN) -> str:
    """Return name, or a variant with a numeric suffix, not present in used (case-insensitive)."""
    lowered = {u.lower() for u in used}
    candidate = name
    counter = 2
    while candidate.lower() in lowered:
        suffix = f"_{counter}"
        candidate = name[:max_len - len(suffix)] + suffix
        counter += 1
    return candidate


def split_by_column(df: pd.DataFrame, column: str) -> dict:
    """Split df into {field value: sub-DataFrame}. Missing values form the '空值' group."""
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")
    keys = df[column].map(lambda v: "空值" if pd.isna(v) else str(v))
    return {str(k): part.copy() for k, part in df.groupby(keys, sort=False)}


def export_dataframe(df: pd.DataFrame, path: str, sheet_name: str = "数据") -> str:
    """Write df to an .xlsx file with one worksheet."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=legal_name(sheet_name), index=False)
    return path


def export_split_files(df: pd.DataFrame, column: str, out_dir: str, formatter=None) -> list:
    """Split df by column values and write one independent Excel file per value.

    The legal field value is used as the worksheet name and the file name.
    formatter: optional callable applied to each sub-table before writing.
    Returns a list of dicts {"原值", "工作表名", "文件路径"}.
    """
    groups = split_by_column(df, column)
    os.makedirs(out_dir, exist_ok=True)
    used = []
    results = []
    for value, part in groups.items():
        name = unique_name(legal_name(value, MAX_SHEET_LEN), used, MAX_SHEET_LEN)
        used.append(name)
        data = formatter(part) if formatter else part
        path = os.path.join(out_dir, f"{name}.xlsx")
        export_dataframe(data, path, sheet_name=name)
        results.append({"原值": value, "工作表名": name, "文件路径": path})
    return results

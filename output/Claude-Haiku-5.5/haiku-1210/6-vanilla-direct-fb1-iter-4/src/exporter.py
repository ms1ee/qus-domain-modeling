"""Data splitting and export to Excel and CSV."""
import codecs
import os
import re

import pandas as pd

INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|\s]+')
MAX_SHEET_LEN = 31


def split_by_column(df: pd.DataFrame, column) -> dict:
    """Split the dataset by the values of a categorical field. Missing values are excluded."""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")
    groups = {}
    for key, subset in df.dropna(subset=[column]).groupby(column, sort=False):
        groups[str(key)] = subset.copy()
    return groups


def sanitize_sheet_name(name, used=None) -> str:
    """Produce a legal and unique Excel worksheet name."""
    text = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_LEN]
    used_lower = {n.lower() for n in (used or [])}
    candidate = text
    counter = 1
    while candidate.lower() in used_lower:
        suffix = f"_{counter}"
        candidate = text[:MAX_SHEET_LEN - len(suffix)] + suffix
        counter += 1
    return candidate


def _ensure_parent(path: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)


def export_dataframe_excel(df: pd.DataFrame, path: str, sheet_name: str = "数据") -> str:
    _ensure_parent(path)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sanitize_sheet_name(sheet_name), index=False)
    return path


def export_groups_to_excel(groups: dict, path: str) -> dict:
    """Write each group to its own worksheet. Returns mapping original key -> sheet name."""
    if not groups:
        raise ValueError("没有可导出的数据分组")
    _ensure_parent(path)
    mapping = {}
    used = []
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for key, subset in groups.items():
            name = sanitize_sheet_name(key, used)
            used.append(name)
            mapping[key] = name
            subset.to_excel(writer, sheet_name=name, index=False)
    return mapping


def export_csv(df: pd.DataFrame, path: str, delimiter: str = ",", encoding: str = "utf-8-sig") -> str:
    if not delimiter:
        raise ValueError("分隔符不能为空")
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"编码无效：{encoding}") from exc
    _ensure_parent(path)
    df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    return path


def export_groups_to_csv(groups: dict, directory: str, delimiter: str = ",",
                         encoding: str = "utf-8-sig") -> list:
    """Batch export each group to a separate CSV file. Returns the written file paths."""
    if not groups:
        raise ValueError("没有可导出的数据分组")
    os.makedirs(directory, exist_ok=True)
    paths = []
    used = set()
    for key, subset in groups.items():
        safe = INVALID_FILENAME_CHARS.sub("_", str(key)).strip("_") or "group"
        name = safe
        counter = 1
        while name.lower() in used:
            name = f"{safe}_{counter}"
            counter += 1
        used.add(name.lower())
        path = os.path.join(directory, f"{name}.csv")
        export_csv(subset, path, delimiter, encoding)
        paths.append(path)
    return paths

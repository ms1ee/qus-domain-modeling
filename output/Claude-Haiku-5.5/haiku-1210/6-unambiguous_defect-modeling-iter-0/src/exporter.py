"""Dataset splitting by categorical field and batch export to Excel / CSV."""
import os
import re
from typing import Callable, Dict, Optional, Set

import pandas as pd

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
MAX_SHEET_NAME_LENGTH = 31


def legal_sheet_name(value, used_names: Optional[Set[str]] = None) -> str:
    """Convert a value into a legal, unique Excel worksheet name."""
    used = used_names if used_names is not None else set()
    name = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = "Sheet"
    name = name[:MAX_SHEET_NAME_LENGTH]
    candidate = name
    counter = 1
    lowered = {n.lower() for n in used}
    while candidate.lower() in lowered:
        suffix = f"_{counter}"
        candidate = name[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        counter += 1
    used.add(candidate)
    return candidate


def safe_filename(value) -> str:
    name = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", str(value)).strip(" .")
    return name or "unnamed"


def _unique_path(directory: str, stem: str, ext: str, used: Set[str]) -> str:
    candidate = stem
    counter = 1
    while f"{candidate}{ext}".lower() in used or os.path.exists(os.path.join(directory, candidate + ext)):
        candidate = f"{stem}_{counter}"
        counter += 1
    filename = candidate + ext
    used.add(filename.lower())
    return os.path.join(directory, filename)


def split_by_field(df: pd.DataFrame, field: str) -> Dict[str, pd.DataFrame]:
    """Split the dataset by the distinct values of a categorical field."""
    if field not in df.columns:
        raise ValueError(f"字段 '{field}' 不存在。")
    key = df[field].map(lambda v: "缺失值" if pd.isna(v) else str(v))
    groups: Dict[str, pd.DataFrame] = {}
    for value, sub in df.groupby(key, sort=False):
        groups[str(value)] = sub.reset_index(drop=True)
    if not groups:
        raise ValueError("数据为空，无法拆分。")
    return groups


def export_split_excel(groups: Dict[str, pd.DataFrame], output_dir: str, base_name: str,
                       formatter: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None):
    """Write each group to an independent .xlsx file whose worksheet is named by the group value."""
    os.makedirs(output_dir, exist_ok=True)
    used_files: Set[str] = set()
    paths = []
    for value, sub in groups.items():
        data = formatter(sub) if formatter else sub
        sheet = legal_sheet_name(value)
        stem = safe_filename(f"{base_name}_{value}")
        path = _unique_path(output_dir, stem, ".xlsx", used_files)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_split_csv(groups: Dict[str, pd.DataFrame], output_dir: str, base_name: str,
                     encoding: str = "utf-8-sig", sep: str = ",",
                     formatter: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None):
    """Batch export each group to an individual CSV file."""
    os.makedirs(output_dir, exist_ok=True)
    used_files: Set[str] = set()
    paths = []
    for value, sub in groups.items():
        data = formatter(sub) if formatter else sub
        stem = safe_filename(f"{base_name}_{value}")
        path = _unique_path(output_dir, stem, ".csv", used_files)
        data.to_csv(path, index=False, encoding=encoding, sep=sep)
        paths.append(path)
    return paths

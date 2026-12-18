"""Rule-based dataset splitting and Excel export."""
import os
import re
from dataclasses import dataclass
from typing import Dict, List, Set

import pandas as pd

import formatter

INVALID_NAME_CHARS = re.compile(r"[\\/?*\[\]:]")
MAX_SHEET_NAME_LENGTH = 31


@dataclass
class ExportFile:
    file_path: str
    file_name: str
    sheet_name: str
    row_count: int


def make_sheet_name(value, used: Set[str]) -> str:
    """Turn a field value into a legal, unique Excel worksheet name."""
    text = "空值" if value is None or pd.isna(value) else str(value)
    name = INVALID_NAME_CHARS.sub("_", text).strip().strip("'")
    if not name:
        name = "未命名"
    name = name[:MAX_SHEET_NAME_LENGTH]
    candidate = name
    counter = 1
    used_lower = {u.lower() for u in used}
    while candidate.lower() in used_lower:
        suffix = f"_{counter}"
        candidate = name[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        counter += 1
    used.add(candidate)
    return candidate


def split_dataset(df: pd.DataFrame, field: str) -> Dict[str, pd.DataFrame]:
    """Split the dataset by the values of a categorical field."""
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    parts: Dict[str, List[pd.DataFrame]] = {}
    for key, sub in df.groupby(field, dropna=False, sort=False):
        label = "空值" if pd.isna(key) else str(key)
        parts.setdefault(label, []).append(sub)
    return {label: pd.concat(subs).sort_index() for label, subs in parts.items()}


def export_split(df, field, output_dir, apply_formatting=False, rules=None) -> List[ExportFile]:
    """Export each group to an independent Excel file whose worksheet is named after the value."""
    groups = split_dataset(df, field)
    if not groups:
        raise ValueError("拆分结果为空，无法导出。")
    output_dir = (output_dir or "").strip()
    if not output_dir:
        raise ValueError("输出目录不能为空。")
    os.makedirs(output_dir, exist_ok=True)

    used_sheets: Set[str] = set()
    used_files: Set[str] = set()
    exported: List[ExportFile] = []
    for label, sub in groups.items():
        sheet_name = make_sheet_name(label, used_sheets)
        file_stem = make_sheet_name(label, used_files)
        data = sub
        if apply_formatting and rules:
            data = formatter.apply_formatting(sub, rules)
        path = os.path.join(output_dir, f"{file_stem}.xlsx")
        try:
            with pd.ExcelWriter(path, engine="openpyxl") as writer:
                data.to_excel(writer, sheet_name=sheet_name, index=False)
        except Exception as exc:
            raise ValueError(f"导出文件失败（{path}）：{exc}") from exc
        exported.append(ExportFile(
            file_path=os.path.abspath(path),
            file_name=os.path.basename(path),
            sheet_name=sheet_name,
            row_count=len(data),
        ))
    return exported

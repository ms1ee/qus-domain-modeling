"""Rule-based dataset splitting by categorical field values and Excel export."""

import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional

import pandas as pd

from src.data_processor import FormattingRule, apply_formatting_rule

INVALID_SHEET_CHARS = re.compile(r"[\[\]:\*\?/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')
MAX_SHEET_NAME_LENGTH = 31
EMPTY_LABEL = "空值"


class SplitError(ValueError):
    """Raised when splitting or exporting fails."""


@dataclass
class OutputFile:
    """An exported file and the worksheet name written into it."""
    file_path: str
    sheet_name: str


def sanitize_sheet_name(name, used_names: Optional[set] = None) -> str:
    """Convert a field value into a legal, unique Excel worksheet name."""
    text = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = EMPTY_LABEL
    text = text[:MAX_SHEET_NAME_LENGTH]
    if used_names is None:
        return text
    lowered = {existing.lower() for existing in used_names}
    candidate = text
    counter = 2
    while candidate.lower() in lowered:
        suffix = f"_{counter}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        counter += 1
    used_names.add(candidate)
    return candidate


def split_dataframe_by_field(df: pd.DataFrame, field: str) -> Dict[str, pd.DataFrame]:
    """Split the dataset into groups keyed by the (string) field value."""
    if field not in df.columns:
        raise SplitError(f"拆分字段 '{field}' 不存在。")
    groups: Dict[str, pd.DataFrame] = {}
    for value, group in df.groupby(field, sort=False, dropna=False):
        label = EMPTY_LABEL if pd.isna(value) else str(value)
        part = group.reset_index(drop=True)
        if label in groups:
            groups[label] = pd.concat([groups[label], part], ignore_index=True)
        else:
            groups[label] = part
    return groups


def _plan_sheets(labels: List[str]) -> Dict[str, str]:
    used: set = set()
    return {label: sanitize_sheet_name(label, used) for label in labels}


def preview_split(df: pd.DataFrame, field: str) -> pd.DataFrame:
    """Preview the split: field values, worksheet names and record counts."""
    groups = split_dataframe_by_field(df, field)
    sheets = _plan_sheets(list(groups.keys()))
    return pd.DataFrame([
        {"取值": label, "工作表名": sheets[label], "记录数": len(group)}
        for label, group in groups.items()
    ], columns=["取值", "工作表名", "记录数"])


def export_split(df: pd.DataFrame, field: str, output_dir: str,
                 apply_rule: Optional[FormattingRule] = None,
                 base_name: str = "拆分结果") -> List[OutputFile]:
    """Export each group to its own Excel file with a single worksheet named by the value."""
    groups = split_dataframe_by_field(df, field)
    sheets = _plan_sheets(list(groups.keys()))
    try:
        os.makedirs(output_dir, exist_ok=True)
    except OSError as exc:
        raise SplitError(f"无法创建导出目录：{exc}") from exc
    used_files: set = set()
    outputs: List[OutputFile] = []
    for label, group in groups.items():
        sheet = sheets[label]
        content = apply_formatting_rule(group, apply_rule) if apply_rule is not None else group
        stem = INVALID_FILE_CHARS.sub("_", f"{base_name}_{sheet}").strip("_") or "拆分结果"
        file_name = f"{stem}.xlsx"
        counter = 2
        while file_name.lower() in used_files:
            file_name = f"{stem}_{counter}.xlsx"
            counter += 1
        used_files.add(file_name.lower())
        path = os.path.join(output_dir, file_name)
        try:
            with pd.ExcelWriter(path, engine="openpyxl") as writer:
                content.to_excel(writer, sheet_name=sheet, index=False)
        except OSError as exc:
            raise SplitError(f"写入文件失败：{exc}") from exc
        outputs.append(OutputFile(os.path.abspath(path), sheet))
    return outputs

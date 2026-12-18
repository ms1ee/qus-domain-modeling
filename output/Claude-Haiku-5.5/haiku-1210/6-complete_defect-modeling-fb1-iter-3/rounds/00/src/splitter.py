"""数据拆分与 Excel 导出模块。"""

import os
import re
from typing import Any, Dict, List, Optional

import pandas as pd

from data_processor import FormattingRule, apply_formatting_rule

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')
MAX_SHEET_NAME_LENGTH = 31
MISSING_LABEL = "缺失值"


def value_to_label(value: Any) -> str:
    """将字段取值转换为文本标签（缺失值使用“缺失值”）。"""
    if pd.isna(value):
        return MISSING_LABEL
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip() or MISSING_LABEL


def sanitize_sheet_name(name: Any, used_names: List[str]) -> str:
    """将取值转换为合法的 Excel 工作表名（去除非法字符、限制 31 字符、去重）。"""
    cleaned = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'").strip()
    if not cleaned:
        cleaned = "Sheet"
    cleaned = cleaned[:MAX_SHEET_NAME_LENGTH]
    existing = {n.lower() for n in used_names}
    candidate = cleaned
    index = 2
    while candidate.lower() in existing:
        suffix = f"_{index}"
        candidate = cleaned[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def sanitize_file_name(name: Any) -> str:
    """将取值转换为合法的文件名主体。"""
    cleaned = INVALID_FILE_CHARS.sub("_", str(name)).strip()[:100]
    return cleaned or "未命名"


def split_by_field(df: pd.DataFrame, column: Any) -> Dict[str, pd.DataFrame]:
    """按分类字段取值拆分，返回 {取值标签: 子数据集}。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    labels = df[column].map(value_to_label)
    groups: Dict[str, pd.DataFrame] = {}
    for label in labels.unique():
        groups[label] = df.loc[labels == label].copy()
    return groups


def write_excel_workbook(sheets: Dict[str, pd.DataFrame], path: str) -> str:
    """将若干 DataFrame 写入同一个 Excel 文件，每个键对应一个工作表。"""
    used: List[str] = []
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, data in sheets.items():
            sheet = sanitize_sheet_name(name, used)
            used.append(sheet)
            data.to_excel(writer, sheet_name=sheet, index=False)
    return path


def export_split_files(df: pd.DataFrame, column: Any, output_dir: str,
                       rule: Optional[FormattingRule] = None) -> List[Dict[str, Any]]:
    """按字段取值拆分并为每个取值输出一个独立 Excel 文件。

    工作表名使用合法化后的取值；若提供 rule 则导出前应用格式化规则。
    返回每个输出文件的信息列表（path、label、sheet_name、row_count）。
    """
    os.makedirs(output_dir, exist_ok=True)
    groups = split_by_field(df, column)
    results: List[Dict[str, Any]] = []
    used_file_names: set = set()
    for label, subset in groups.items():
        data = subset.reset_index(drop=True)
        if rule is not None and not rule.is_empty():
            data = apply_formatting_rule(data, rule)
        base = sanitize_file_name(label)
        file_name = base
        index = 2
        while (file_name.lower() in used_file_names
               or os.path.exists(os.path.join(output_dir, file_name + ".xlsx"))):
            file_name = f"{base}_{index}"
            index += 1
        used_file_names.add(file_name.lower())
        sheet = sanitize_sheet_name(label, [])
        path = os.path.join(output_dir, file_name + ".xlsx")
        write_excel_workbook({sheet: data}, path)
        results.append({
            "path": path,
            "label": label,
            "sheet_name": sheet,
            "row_count": len(data),
        })
    return results

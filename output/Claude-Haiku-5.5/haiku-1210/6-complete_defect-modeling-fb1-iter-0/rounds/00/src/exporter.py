"""数据拆分与导出模块。"""

from __future__ import annotations

import os
import re

import pandas as pd

from formatting import apply_formatting_rule

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')
MAX_SHEET_NAME_LENGTH = 31


def to_text(value) -> str:
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def is_legal_sheet_name(name) -> bool:
    """检查工作表名称是否符合 Excel 规则。"""
    if not isinstance(name, str) or not name.strip():
        return False
    if len(name) > MAX_SHEET_NAME_LENGTH:
        return False
    if INVALID_SHEET_CHARS.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def sanitize_sheet_name(name, existing=()) -> str:
    """将字段取值转换为合法且唯一的工作表名称。"""
    text = INVALID_SHEET_CHARS.sub("_", to_text(name)).strip().strip("'")
    text = text[:MAX_SHEET_NAME_LENGTH] or "Sheet"
    existing_lower = {str(e).lower() for e in existing}
    candidate = text
    idx = 1
    while candidate.lower() in existing_lower:
        suffix = f"_{idx}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        idx += 1
    return candidate


def split_by_field(df: pd.DataFrame, field: str, selected_values=None) -> dict:
    """按分类字段取值拆分数据，返回 {合法工作表名: 子数据集}。"""
    if not isinstance(df, pd.DataFrame):
        raise TypeError("数据必须为 pandas.DataFrame 类型。")
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    not_null = df[field].notna()
    keys = df[field].map(to_text)
    unique_values = list(dict.fromkeys(keys[not_null]))
    if selected_values is not None:
        wanted = [to_text(v) for v in selected_values]
        missing = [v for v in wanted if v not in unique_values]
        if missing:
            raise ValueError("取值不存在：" + "、".join(missing))
        unique_values = [v for v in unique_values if v in wanted]
    if not unique_values:
        raise ValueError("没有可用于拆分的取值。")
    result = {}
    for value in unique_values:
        mask = not_null & (keys == value)
        sheet = sanitize_sheet_name(value, existing=list(result.keys()))
        result[sheet] = df.loc[mask].reset_index(drop=True)
    return result


def _prepare(df, rule, numeric_columns, date_columns, string_columns):
    if rule is None:
        return df
    return apply_formatting_rule(df, rule, numeric_columns, date_columns, string_columns)


def export_split_workbook(splits: dict, output_path: str, formatting_rule=None,
                          numeric_columns=(), date_columns=(), string_columns=()) -> dict:
    """将拆分结果导出为一个 Excel 文件，每个取值一个工作表。"""
    if not splits:
        raise ValueError("没有可导出的数据。")
    directory = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(directory, exist_ok=True)
    sheets_info = []
    try:
        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            for name, sub in splits.items():
                out = _prepare(sub, formatting_rule, numeric_columns, date_columns, string_columns)
                out.to_excel(writer, sheet_name=name, index=False)
                sheets_info.append({"name": name, "rowCount": int(len(out))})
    except PermissionError as exc:
        raise ValueError(f"无法写入文件，请确认文件未被其他程序占用：{output_path}") from exc
    return {
        "filePath": os.path.abspath(output_path),
        "appliedFormatting": formatting_rule is not None,
        "sheets": sheets_info,
    }


def export_split_files(splits: dict, output_dir: str, base_name: str, formatting_rule=None,
                       numeric_columns=(), date_columns=(), string_columns=()) -> list:
    """每个取值导出为独立的 Excel 文件。"""
    if not splits:
        raise ValueError("没有可导出的数据。")
    os.makedirs(output_dir, exist_ok=True)
    results = []
    for name, sub in splits.items():
        file_name = INVALID_FILE_CHARS.sub("_", f"{base_name}_{name}") + ".xlsx"
        path = os.path.join(output_dir, file_name)
        results.append(export_split_workbook(
            {name: sub}, path, formatting_rule, numeric_columns, date_columns, string_columns
        ))
    return results

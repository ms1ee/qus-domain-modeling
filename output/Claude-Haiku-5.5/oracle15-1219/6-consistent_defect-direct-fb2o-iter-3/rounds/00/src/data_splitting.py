"""数据拆分与导出：按分类字段拆分、Excel/CSV 批量导出及导出格式规则应用。"""

import os

import pandas as pd

from data_processor import format_numeric_columns, process_strings, standardize_dates
from utils import check_column, legal_sheet_name, numeric_columns, sanitize_filename


def split_by_column(df, column):
    """按分类字段取值拆分数据，返回 {取值字符串: DataFrame}。空值记录不参与拆分。"""
    check_column(df, column)
    valid = df.dropna(subset=[column])
    if valid.empty:
        raise ValueError("所选拆分字段没有有效取值。")
    groups = {}
    for value, sub in valid.groupby(column, sort=False):
        groups[str(value)] = sub.reset_index(drop=True)
    return groups


def apply_format_rules(df, rules):
    """应用导出格式规则：小数位、ISO 8601 日期、字符串处理。"""
    if not rules:
        return df
    result = df
    decimals = rules.get("decimals")
    if decimals is not None:
        num_cols = numeric_columns(result)
        if num_cols:
            result = format_numeric_columns(result, num_cols, decimals, "decimal")
    date_cols = [c for c in rules.get("date_columns", []) if c in result.columns]
    if date_cols:
        result = standardize_dates(result, date_cols, bool(rules.get("date_with_time", False)))
    string_mode = rules.get("string_mode")
    string_cols = [c for c in rules.get("string_columns", []) if c in result.columns]
    if string_mode and string_cols:
        result = process_strings(result, string_cols, string_mode)
    return result


def _unique_filename(base, ext, used):
    name = f"{base}{ext}"
    idx = 1
    while name.lower() in used:
        name = f"{base}_{idx}{ext}"
        idx += 1
    used.add(name.lower())
    return name


def export_split_excel(groups, out_dir, base_name, rules=None):
    """将每个分组输出为独立 Excel 文件；工作表名使用合法化后的分组取值。
    返回记录列表：分组值、工作表名、是否已调整、文件、记录数。"""
    os.makedirs(out_dir, exist_ok=True)
    used_files = set()
    records = []
    for value, sub in groups.items():
        sheet = legal_sheet_name(value)
        data = apply_format_rules(sub, rules) if rules else sub
        fname = _unique_filename(f"{sanitize_filename(base_name)}_{sanitize_filename(value)}", ".xlsx", used_files)
        path = os.path.join(out_dir, fname)
        data.to_excel(path, sheet_name=sheet, index=False, engine="openpyxl")
        records.append({
            "分组值": value,
            "工作表名": sheet,
            "是否已调整": sheet != str(value),
            "文件": path,
            "记录数": len(data),
        })
    return records


def export_csv_files(groups, out_dir, base_name, delimiter=",", encoding="utf-8-sig", rules=None):
    """批量导出为 CSV 文件，每个分组一个文件。返回记录列表。"""
    os.makedirs(out_dir, exist_ok=True)
    used_files = set()
    records = []
    for value, sub in groups.items():
        data = apply_format_rules(sub, rules) if rules else sub
        fname = _unique_filename(f"{sanitize_filename(base_name)}_{sanitize_filename(value)}", ".csv", used_files)
        path = os.path.join(out_dir, fname)
        data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        records.append({"分组值": value, "文件": path, "记录数": len(data)})
    return records
</replace>

"""数据拆分与 Excel 导出模块。"""
import math
import os
import re

import pandas as pd

from formatting import apply_rules

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')


def check_sheet_name(name):
    """检查工作表名称是否合法，返回 (是否合法, 原因)。"""
    text = str(name)
    if text.strip() == "":
        return False, "工作表名称不能为空"
    if len(text) > MAX_SHEET_NAME_LENGTH:
        return False, f"工作表名称长度不能超过 {MAX_SHEET_NAME_LENGTH} 个字符"
    if _INVALID_SHEET_CHARS.search(text):
        return False, "工作表名称不能包含 : \\ / ? * [ ] 字符"
    if text.startswith("'") or text.endswith("'"):
        return False, "工作表名称不能以单引号开头或结尾"
    return True, ""


def _is_missing(value):
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _unique_name(base, used_lower):
    candidate = base
    index = 2
    while candidate.lower() in used_lower:
        suffix = f"_{index}"
        candidate = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def sanitize_sheet_name(value, used):
    """将非法取值修正为合法工作表名称，并保证与已用名称不重复。"""
    text = "空值" if _is_missing(value) else str(value)
    text = _INVALID_SHEET_CHARS.sub("_", text).strip().strip("'").strip()
    if not text:
        text = "Sheet"
    base = text[:MAX_SHEET_NAME_LENGTH]
    return _unique_name(base, {u.lower() for u in used})


def split_by_column(df, column):
    """
    按分类字段的取值拆分数据。
    返回 (groups, renamed)：groups 为 {合法工作表名: DataFrame}，
    renamed 为 [(原取值, 修正后名称)] 列表。
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    groups = {}
    renamed = []
    used = set()
    for value, part in df.groupby(column, sort=False, dropna=False):
        raw = "空值" if _is_missing(value) else str(value)
        ok, _ = check_sheet_name(raw)
        if ok and raw.lower() not in {u.lower() for u in used}:
            name = raw
        else:
            name = sanitize_sheet_name(raw, used)
        used.add(name)
        if name != raw:
            renamed.append((raw, name))
        groups[name] = part.reset_index(drop=True)
    return groups, renamed


def _write_workbook(path, sheets, rules=None):
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, df in sheets.items():
            data = apply_rules(df, rules) if rules else df
            data.to_excel(writer, sheet_name=name, index=False)


def export_split(groups, output_dir, mode="separate", base_name="split_result", rules=None):
    """
    导出拆分结果。
    mode="separate"：每个取值输出一个独立 Excel 文件，工作表名为取值；
    mode="single"：所有取值输出为一个 Excel 文件的多个工作表。
    rules 为可选的格式化规则列表，导出前应用。返回生成的文件路径列表。
    """
    if not groups:
        raise ValueError("没有可导出的数据")
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    if mode == "separate":
        used_files = set()
        for name, df in groups.items():
            stem = _INVALID_FILE_CHARS.sub("_", name).strip() or "Sheet"
            filename = f"{stem}.xlsx"
            counter = 2
            while filename.lower() in used_files:
                filename = f"{stem}_{counter}.xlsx"
                counter += 1
            used_files.add(filename.lower())
            path = os.path.join(output_dir, filename)
            _write_workbook(path, {name: df}, rules)
            paths.append(path)
    elif mode == "single":
        stem = _INVALID_FILE_CHARS.sub("_", base_name).strip() or "split_result"
        path = os.path.join(output_dir, f"{stem}.xlsx")
        _write_workbook(path, groups, rules)
        paths.append(path)
    else:
        raise ValueError(f"不支持的导出方式：{mode}")
    return paths
</parser_error>

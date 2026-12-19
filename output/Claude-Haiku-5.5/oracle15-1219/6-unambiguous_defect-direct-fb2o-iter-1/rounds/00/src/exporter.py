"""数据拆分与导出模块：按字段拆分、Excel 与 CSV 导出。"""
import codecs
import os
import re

import pandas as pd

INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')
MAX_SHEET_NAME_LENGTH = 31


def make_unique(name, used, max_length=None):
    """在已用名称中保证名称唯一（大小写不敏感）。"""
    lowered = {u.lower() for u in used}
    if name.lower() not in lowered:
        return name
    i = 2
    while True:
        suffix = f"_{i}"
        base = name if max_length is None else name[:max_length - len(suffix)]
        candidate = base + suffix
        if candidate.lower() not in lowered:
            return candidate
        i += 1


def sanitize_sheet_name(value, used_names=()):
    """将字段值转换为合法的 Excel 工作表名称。"""
    name = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    name = name[:MAX_SHEET_NAME_LENGTH] or "Sheet"
    return make_unique(name, list(used_names), MAX_SHEET_NAME_LENGTH)


def sanitize_file_name(value):
    """将字段值转换为合法的文件名。"""
    name = INVALID_FILE_CHARS.sub("_", str(value)).strip(" .")
    return name or "data"


def split_by_field(df, field):
    """按字段取值拆分数据，返回 {取值标签: DataFrame}。"""
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}。")
    groups = {}
    for key, sub in df.groupby(field, sort=False, dropna=False):
        label = "未知" if pd.isna(key) else str(key)
        label = make_unique(label, list(groups))
        groups[label] = sub.reset_index(drop=True)
    return groups


def export_excel(groups, output_path, mode="single"):
    """导出拆分结果为 Excel。

    mode="single"：一个 Excel 文件，每个字段值对应一个工作表（工作表名为合法字段值）。
    mode="separate"：每个字段值输出为独立的 Excel 文件（output_path 为目录）。
    返回生成的文件路径列表。
    """
    if not groups:
        raise ValueError("没有可导出的数据。")
    if mode == "single":
        path = output_path if output_path.lower().endswith(".xlsx") else output_path + ".xlsx"
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        used = []
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for label, sub in groups.items():
                sheet = sanitize_sheet_name(label, used)
                used.append(sheet)
                sub.to_excel(writer, sheet_name=sheet, index=False)
        return [path]
    if mode == "separate":
        os.makedirs(output_path, exist_ok=True)
        used_files = []
        written = []
        for label, sub in groups.items():
            file_base = make_unique(sanitize_file_name(label), used_files)
            used_files.append(file_base)
            path = os.path.join(output_path, file_base + ".xlsx")
            with pd.ExcelWriter(path, engine="openpyxl") as writer:
                sub.to_excel(writer, sheet_name=sanitize_sheet_name(label), index=False)
            written.append(path)
        return written
    raise ValueError("导出方式仅支持 single 或 separate。")


def export_csv_batch(groups, output_dir, encoding="utf-8-sig", sep=","):
    """批量导出为 CSV 文件，每个字段值一个文件，返回文件路径列表。"""
    if not groups:
        raise ValueError("没有可导出的数据。")
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}。") from exc
    os.makedirs(output_dir, exist_ok=True)
    used = []
    paths = []
    for label, sub in groups.items():
        name = make_unique(sanitize_file_name(label), used)
        used.append(name)
        path = os.path.join(output_dir, name + ".csv")
        sub.to_csv(path, index=False, sep=sep, encoding=encoding)
        paths.append(path)
    return paths


def export_dataframe(df, path):
    """导出单个 DataFrame，按扩展名选择 .xlsx 或 .csv 格式。"""
    ext = os.path.splitext(path)[1].lower()
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    if ext == ".xlsx":
        df.to_excel(path, index=False, engine="openpyxl")
    elif ext == ".csv":
        df.to_csv(path, index=False, encoding="utf-8-sig")
    else:
        raise ValueError("导出文件仅支持 .xlsx 或 .csv 格式。")
    return path

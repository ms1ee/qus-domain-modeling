"""数据拆分与导出：按字段值拆分数据集，导出为独立 Excel 文件或 CSV 文件。"""
import os
import re

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _key_text(value):
    if pd.isna(value):
        return "空值"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    text = str(value).strip()
    return text if text else "空白"


def split_by_field(df, field):
    """按字段值拆分数据集，返回 {字段值: 子数据集}（保持首次出现顺序）。"""
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    keys = df[field].map(_key_text)
    partitions = {}
    for key, group in df.groupby(keys, sort=False):
        partitions[str(key)] = group.reset_index(drop=True)
    return partitions


def legal_sheet_name(name, used=None):
    """将任意文本转换为合法的 Excel 工作表名（不含非法字符、不超过 31 字符、不重复）。"""
    used = set() if used is None else used
    text = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    text = text or "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    candidate = text
    lowered = {u.lower() for u in used}
    index = 2
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = text[: MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def safe_filename(name):
    text = _INVALID_FILE_CHARS.sub("_", str(name)).strip().rstrip(".")
    return text[:80] or "空值"


def _unique_path(path, used):
    base, ext = os.path.splitext(path)
    candidate = path
    index = 2
    while candidate.lower() in used:
        candidate = f"{base}_{index}{ext}"
        index += 1
    used.add(candidate.lower())
    return candidate


def export_split_excel(partitions, output_dir, base_name, formatter=None):
    """每个分区导出为一个独立 Excel 文件，工作表名为合法化后的字段值。"""
    os.makedirs(output_dir, exist_ok=True)
    used = set()
    paths = []
    for key, part in partitions.items():
        data = formatter(part) if formatter else part
        file_name = f"{safe_filename(base_name)}_{safe_filename(key)}.xlsx"
        path = _unique_path(os.path.join(output_dir, file_name), used)
        sheet = legal_sheet_name(key)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_split_csv(partitions, output_dir, base_name, sep=",",
                     encoding="utf-8-sig", formatter=None):
    """每个分区导出为一个 CSV 文件。"""
    os.makedirs(output_dir, exist_ok=True)
    used = set()
    paths = []
    for key, part in partitions.items():
        data = formatter(part) if formatter else part
        file_name = f"{safe_filename(base_name)}_{safe_filename(key)}.csv"
        path = _unique_path(os.path.join(output_dir, file_name), used)
        data.to_csv(path, index=False, sep=sep, encoding=encoding)
        paths.append(path)
    return paths

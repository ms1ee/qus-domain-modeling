"""数据拆分与导出模块：按字段拆分、Excel 独立文件导出、CSV 批量导出。"""
import codecs
import os
import re

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
ALLOWED_SEPARATORS = (",", ";", "\t", "|", " ")
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')


def sanitize_sheet_name(name, used_names):
    """将字段值转换为合法的 Excel 工作表名（去除非法字符、限制长度、避免重名）。"""
    text = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'").strip()
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    lowered = {n.lower() for n in used_names}
    candidate = text
    counter = 1
    while candidate.lower() in lowered:
        suffix = f"_{counter}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        counter += 1
    used_names.add(candidate)
    return candidate


def sanitize_file_name(name):
    text = _INVALID_FILE_CHARS.sub("_", str(name)).strip(" ._")
    text = text[:100]
    return text or "数据"


def _unique_file_name(base, extension, used_lower):
    candidate = f"{base}{extension}"
    counter = 1
    while candidate.lower() in used_lower:
        candidate = f"{base}_{counter}{extension}"
        counter += 1
    used_lower.add(candidate.lower())
    return candidate


def _result_record(file_name, file_format, path):
    return {"fileName": file_name, "format": file_format, "outputPath": path}


def split_by_field(df, field):
    """按分类字段值拆分数据，返回 {类别名称: DataFrame}。"""
    if field not in df.columns:
        raise ValueError(f"字段不存在: {field}")
    groups = {}
    for key, part in df.groupby(field, sort=False, dropna=False):
        name = "未知" if pd.isna(key) else str(key)
        if name in groups:
            groups[name] = pd.concat([groups[name], part])
        else:
            groups[name] = part.copy()
    if not groups:
        raise ValueError("拆分结果为空。")
    return groups


def export_excel(groups, output_dir, formatter=None, include_index=False):
    """每个类别输出一个独立 Excel 文件，工作表名称使用合法化后的类别值。"""
    os.makedirs(output_dir, exist_ok=True)
    results = []
    used_files = set()
    for category, data in groups.items():
        out_df = formatter(data) if formatter else data
        file_name = _unique_file_name(sanitize_file_name(category), ".xlsx", used_files)
        path = os.path.join(output_dir, file_name)
        sheet_name = sanitize_sheet_name(category, set())
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            out_df.to_excel(writer, sheet_name=sheet_name, index=include_index)
        results.append(_result_record(file_name, "xlsx", path))
    return results


def export_csv(groups, output_dir, encoding="utf-8-sig", separator=",",
               include_header=True, formatter=None):
    """批量导出 CSV 文件，每个类别一个文件。"""
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码: {encoding}") from exc
    if separator not in ALLOWED_SEPARATORS:
        raise ValueError("不支持的分隔符。")
    os.makedirs(output_dir, exist_ok=True)
    results = []
    used_files = set()
    for category, data in groups.items():
        out_df = formatter(data) if formatter else data
        file_name = _unique_file_name(sanitize_file_name(category), ".csv", used_files)
        path = os.path.join(output_dir, file_name)
        out_df.to_csv(path, sep=separator, index=False,
                      header=include_header, encoding=encoding)
        results.append(_result_record(file_name, "csv", path))
    return results

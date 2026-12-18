"""数据拆分与导出模块：按字段拆分、合法工作表名、Excel/CSV 批量导出。"""
import codecs
import os
import re

import pandas as pd

SHEET_NAME_MAX = 31
CSV_SEPARATORS = (",", ";", "\t")
_ILLEGAL_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_ILLEGAL_FILE_CHARS = re.compile(r'[\\/*?:"<>|]')


def check_split_field(df, field):
    """校验拆分字段：存在且唯一值数量合理。返回唯一值数量。"""
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    nunique = int(df[field].nunique(dropna=False))
    if nunique < 1:
        raise ValueError("拆分字段没有有效取值")
    if nunique > 255:
        raise ValueError(f"字段唯一值过多（{nunique}个），不适合作为拆分依据")
    return nunique


def split_by_field(df, field):
    """按字段取值拆分数据，返回 {取值标签: DataFrame}。缺失值归入“缺失值”组。"""
    check_split_field(df, field)
    groups = {}
    for value in pd.unique(df[field]):
        if pd.isna(value):
            mask = df[field].isna()
            label = "缺失值"
        else:
            mask = df[field] == value
            label = str(value)
        if label in groups:
            idx = 1
            while f"{label}_{idx}" in groups:
                idx += 1
            label = f"{label}_{idx}"
        groups[label] = df[mask].reset_index(drop=True)
    return groups


def legal_sheet_name(name, used=None):
    """将任意取值转换为合法的 Excel 工作表名（去除非法字符、限制31字符、保证唯一）。"""
    used = set() if used is None else used
    base = _ILLEGAL_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    base = base[:SHEET_NAME_MAX] or "Sheet"
    candidate = base
    idx = 1
    lowered = {u.lower() for u in used}
    while candidate.lower() in lowered:
        suffix = f"_{idx}"
        candidate = base[:SHEET_NAME_MAX - len(suffix)] + suffix
        idx += 1
    used.add(candidate)
    return candidate


def _unique_file_path(directory, stem, ext):
    base = _ILLEGAL_FILE_CHARS.sub("_", str(stem)).strip()[:100] or "group"
    path = os.path.join(directory, f"{base}{ext}")
    idx = 1
    while os.path.exists(path):
        path = os.path.join(directory, f"{base}_{idx}{ext}")
        idx += 1
    return path


def export_split_excel(groups, output_dir, formatter=None):
    """每个分组输出一个独立的 Excel 文件，工作表名取合法化后的字段值。

    formatter 为可选的 DataFrame->DataFrame 函数，用于导出前应用格式化规则。
    返回导出文件信息列表。
    """
    os.makedirs(output_dir, exist_ok=True)
    results = []
    for label, sub in groups.items():
        out_df = formatter(sub) if formatter else sub
        path = _unique_file_path(output_dir, label, ".xlsx")
        sheet = legal_sheet_name(label)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            out_df.to_excel(writer, sheet_name=sheet, index=False)
        results.append({"filePath": path, "format": "xlsx",
                        "worksheet": sheet, "rows": len(out_df)})
    return results


def export_split_csv(groups, output_dir, encoding="utf-8-sig", sep=",", formatter=None):
    """批量导出 CSV 文件。返回导出文件信息列表。"""
    if sep not in CSV_SEPARATORS:
        raise ValueError("不支持的CSV分隔符")
    try:
        codecs.lookup(encoding)
    except LookupError:
        raise ValueError(f"不支持的编码：{encoding}")
    os.makedirs(output_dir, exist_ok=True)
    results = []
    for label, sub in groups.items():
        out_df = formatter(sub) if formatter else sub
        path = _unique_file_path(output_dir, label, ".csv")
        out_df.to_csv(path, index=False, encoding=encoding, sep=sep)
        results.append({"filePath": path, "format": "csv", "rows": len(out_df)})
    return results

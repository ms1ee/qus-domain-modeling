"""数据拆分与导出：按字段拆分、Excel 多工作表导出、批量 CSV 导出。"""
import os
import re

import pandas as pd

INVALID_SHEET_CHARS = re.compile(r"[\\/?*\[\]:]")
MAX_SHEET_LEN = 31
MISSING_LABEL = "缺失值"
_RESERVED_SHEET_NAMES = {"history"}


def is_valid_sheet_name(name):
    """检查字符串能否作为 Excel 工作表名称。"""
    if not isinstance(name, str) or not name.strip():
        return False
    if len(name) > MAX_SHEET_LEN:
        return False
    if INVALID_SHEET_CHARS.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    if name.lower() in _RESERVED_SHEET_NAMES:
        return False
    return True


def to_legal_sheet_name(value):
    """将任意取值转换为合法工作表名称（非法字符替换为下划线，截断到 31 字符）。"""
    text = MISSING_LABEL if pd.isna(value) else str(value)
    text = INVALID_SHEET_CHARS.sub("_", text).strip().strip("'")
    if not text:
        text = "Sheet"
    if text.lower() in _RESERVED_SHEET_NAMES:
        text = f"{text}_"
    return text[:MAX_SHEET_LEN]


def make_unique_names(names, max_len=MAX_SHEET_LEN):
    """保证名称在大小写不敏感的前提下唯一，冲突时追加 _2、_3 ..."""
    used = set()
    result = []
    for name in names:
        candidate = name[:max_len]
        index = 2
        while candidate.lower() in used:
            suffix = f"_{index}"
            candidate = name[:max_len - len(suffix)] + suffix
            index += 1
        used.add(candidate.lower())
        result.append(candidate)
    return result


def check_split_values(parts):
    """检查拆分取值能否作为工作表名称，返回检查结果列表。"""
    keys = list(parts.keys())
    names = make_unique_names([to_legal_sheet_name(k) for k in keys])
    rows = []
    for key, name in zip(keys, names):
        rows.append({
            "原始值": key,
            "工作表名称": name,
            "是否修改": "是" if name != key else "否",
            "记录数": int(len(parts[key])),
        })
    return rows


def split_by_field(df, field):
    """按字段取值拆分数据集，返回 {取值字符串: DataFrame}。"""
    if field not in df.columns:
        raise KeyError(f"字段不存在：{field}")
    keys = df[field].map(lambda v: MISSING_LABEL if pd.isna(v) else str(v))
    parts = {}
    for key in pd.unique(keys):
        parts[str(key)] = df[keys == key].reset_index(drop=True)
    return parts


def export_split_excel(parts, path, formatter=None):
    """将拆分结果导出为一个 Excel 文件，每个取值一个工作表。"""
    if not parts:
        raise ValueError("没有可导出的数据。")
    names = make_unique_names([to_legal_sheet_name(k) for k in parts.keys()])
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for sheet_name, sub in zip(names, parts.values()):
            data = formatter(sub) if formatter else sub
            data.to_excel(writer, sheet_name=sheet_name, index=False)
    return path


def _safe_filename(text):
    cleaned = re.sub(r'[\\/:*?"<>|]', "_", str(text)).strip()
    return cleaned or "未命名"


def export_split_csv(parts, directory, sep=",", encoding="utf-8-sig", formatter=None):
    """批量导出为多个 CSV 文件，返回文件路径列表。"""
    if not parts:
        raise ValueError("没有可导出的数据。")
    os.makedirs(directory, exist_ok=True)
    base_names = make_unique_names([_safe_filename(k) for k in parts.keys()], max_len=100)
    paths = []
    for base, sub in zip(base_names, parts.values()):
        data = formatter(sub) if formatter else sub
        path = os.path.join(directory, f"{base}.csv")
        data.to_csv(path, sep=sep, index=False, encoding=encoding)
        paths.append(path)
    return paths


def export_dataframe_csv(df, path, sep=",", encoding="utf-8-sig"):
    """导出单个 DataFrame 为 CSV。"""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    df.to_csv(path, sep=sep, index=False, encoding=encoding)
    return path

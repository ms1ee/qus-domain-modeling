"""数据拆分与导出：按分类字段拆分，输出 Excel 与 CSV，并处理合法的工作表/文件名。"""
import codecs
import os
import re

import pandas as pd

MAX_SHEET_LEN = 31
_ILLEGAL_SHEET_CHARS = re.compile(r"[\\/?*:\[\]]")
_ILLEGAL_FILE_CHARS = re.compile(r'[\\/:*?"<>|\[\]\x00-\x1f]')


def is_legal_sheet_name(name) -> bool:
    """判断名称是否可直接作为 Excel 工作表名。"""
    text = str(name)
    return (0 < len(text) <= MAX_SHEET_LEN
            and not _ILLEGAL_SHEET_CHARS.search(text)
            and not text.startswith("'") and not text.endswith("'"))


def sanitize_sheet_name(value) -> str:
    """将任意值转换为合法的工作表名。"""
    text = _ILLEGAL_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    text = text[:MAX_SHEET_LEN].strip()
    return text or "Sheet"


def _unique_names(keys, sanitizer, max_len=None) -> dict:
    result = {}
    used = set()
    for key in keys:
        base = sanitizer(key)
        name = base
        n = 2
        while name.lower() in used:
            suffix = f"_{n}"
            limit = max_len if max_len else len(base) + len(suffix)
            name = base[:limit - len(suffix)] + suffix
            n += 1
        used.add(name.lower())
        result[key] = name
    return result


def make_sheet_names(keys) -> dict:
    """为分类值生成唯一且合法的工作表名映射 {原值: 工作表名}。"""
    return _unique_names(list(keys), sanitize_sheet_name, MAX_SHEET_LEN)


def make_file_names(keys) -> dict:
    """为分类值生成唯一且合法的文件名（不含扩展名）映射。"""
    def _sanitize(value):
        text = _ILLEGAL_FILE_CHARS.sub("_", str(value)).strip().strip(".")
        return text[:100] or "file"
    return _unique_names(list(keys), _sanitize, 100)


def split_by_category(df: pd.DataFrame, column) -> dict:
    """按分类字段值拆分数据，返回 {分类值(str): DataFrame}。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    groups = {}
    for key, sub in df.groupby(column, sort=False, dropna=True):
        groups[str(key)] = sub.reset_index(drop=True)
    if not groups:
        raise ValueError("拆分字段没有有效的分类值")
    return groups


def export_split_excel(groups: dict, output_dir: str, mode: str = "files",
                       formatter=None, base_name: str = "split_result") -> list:
    """导出拆分结果为 Excel。mode='files' 每组一个文件；mode='sheets' 每组一个工作表。"""
    if mode not in ("files", "sheets"):
        raise ValueError("输出方式无效")
    if not groups:
        raise ValueError("没有可导出的数据")
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    if mode == "files":
        file_names = make_file_names(list(groups.keys()))
        for key, sub in groups.items():
            out = formatter(sub) if formatter else sub
            path = os.path.join(output_dir, f"{file_names[key]}.xlsx")
            out.to_excel(path, index=False, engine="openpyxl")
            paths.append(path)
    else:
        sheet_names = make_sheet_names(list(groups.keys()))
        path = os.path.join(output_dir, f"{base_name}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for key, sub in groups.items():
                out = formatter(sub) if formatter else sub
                out.to_excel(writer, sheet_name=sheet_names[key], index=False)
        paths.append(path)
    return paths


def export_csv_batch(groups: dict, output_dir: str, delimiter: str = ",",
                     encoding: str = "utf-8-sig", formatter=None) -> list:
    """批量导出为 CSV 文件，每组一个文件。"""
    if not groups:
        raise ValueError("没有可导出的数据")
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    os.makedirs(output_dir, exist_ok=True)
    file_names = make_file_names(list(groups.keys()))
    paths = []
    for key, sub in groups.items():
        out = formatter(sub) if formatter else sub
        path = os.path.join(output_dir, f"{file_names[key]}.csv")
        out.to_csv(path, index=False, sep=delimiter, encoding=encoding)
        paths.append(path)
    return paths

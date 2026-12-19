"""数据文件读取、元数据解析、缺失统计与导出。"""

import os
import re

import pandas as pd

from .analysis import field_type, is_categorical

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
MAX_SHEET_NAME_LENGTH = 31
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


def read_workbook(path):
    """读取 Excel 文件的全部工作表，返回 {工作表名: DataFrame}。"""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    try:
        sheets = pd.read_excel(path, sheet_name=None)
    except ImportError as exc:
        raise ValueError(f"缺少读取依赖（读取 .xls 需要 xlrd 库）：{exc}") from exc
    except Exception as exc:  # 文件损坏或格式不正确
        raise ValueError(f"无法读取文件：{exc}") from exc
    if not sheets:
        raise ValueError("文件中没有工作表。")
    return {str(name): df for name, df in sheets.items()}


def field_metadata(df):
    """字段元数据：字段名、数据类型、缺失比例、唯一值数量、是否分类字段。"""
    rows = []
    total = len(df)
    for column in df.columns:
        series = df[column]
        missing_ratio = float(series.isna().mean()) if total else 0.0
        rows.append({
            "字段名": str(column),
            "数据类型": field_type(series),
            "缺失比例": round(missing_ratio, 4),
            "唯一值数量": int(series.nunique(dropna=True)),
            "是否分类字段": "是" if is_categorical(series) else "否",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失比例", "唯一值数量", "是否分类字段"])


def missing_record_stats(df):
    """按记录维度统计缺失情况：记录总数、含缺失值的记录数及占比。"""
    total = len(df)
    with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    ratio = (with_missing / total) if total else 0.0
    return {"total": total, "with_missing": with_missing, "ratio": ratio}


def export_excel(df, path, sheet_name="数据"):
    """导出为 Excel 文件。"""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    df.to_excel(path, index=False, sheet_name=sheet_name)
    return os.path.abspath(path)


def export_csv(df, path, delimiter=",", encoding="utf-8-sig"):
    """导出为 CSV 文件。"""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    df.to_csv(path, index=False, sep=delimiter, encoding=encoding)
    return os.path.abspath(path)


def split_by_field(df, field):
    """按字段取值拆分数据集，返回 {字段值: DataFrame}。"""
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    groups = {}
    for value, sub in df.groupby(field, dropna=True, sort=False):
        groups[str(value)] = sub.reset_index(drop=True)
    return groups


def sanitize_sheet_name(name, used):
    """将字段值转换为合法的 Excel 工作表名（去除非法字符、限长、避免重名）。

    used 为已使用名称的集合（小写形式），函数会把新名称加入该集合。
    """
    cleaned = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not cleaned:
        cleaned = "Sheet"
    cleaned = cleaned[:MAX_SHEET_NAME_LENGTH]
    base = cleaned
    index = 1
    while cleaned.lower() in used:
        suffix = f"_{index}"
        cleaned = base[: MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(cleaned.lower())
    return cleaned


def sanitize_file_name(name):
    """将名称转换为合法的文件名片段。"""
    cleaned = INVALID_FILE_CHARS.sub("_", str(name)).strip("_")
    return cleaned[:100] or "unnamed"


def write_split_workbooks(groups, directory, base_name, formatter=None):
    """每个拆分结果输出为一个独立 Excel 文件，工作表名取自字段值。

    formatter: 可选的 DataFrame -> DataFrame 函数，用于应用格式化规则。
    返回生成的文件路径列表。
    """
    os.makedirs(directory, exist_ok=True)
    used_files = set()
    used_sheets = set()
    paths = []
    for value, group in groups.items():
        data = formatter(group) if formatter else group
        sheet_name = sanitize_sheet_name(value, used_sheets)
        file_stem = sanitize_file_name(f"{base_name}_{value}")
        file_name = f"{file_stem}.xlsx"
        index = 1
        while file_name.lower() in used_files:
            file_name = f"{file_stem}_{index}.xlsx"
            index += 1
        used_files.add(file_name.lower())
        path = os.path.join(directory, file_name)
        data.to_excel(path, index=False, sheet_name=sheet_name)
        paths.append(os.path.abspath(path))
    return paths


def write_csv_batch(tables, directory, delimiter=",", encoding="utf-8-sig", formatter=None):
    """批量导出 CSV：tables 为 {名称: DataFrame}，返回文件路径列表。"""
    os.makedirs(directory, exist_ok=True)
    used = set()
    paths = []
    for name, df in tables.items():
        data = formatter(df) if formatter else df
        stem = sanitize_file_name(name)
        file_name = f"{stem}.csv"
        index = 1
        while file_name.lower() in used:
            file_name = f"{stem}_{index}.csv"
            index += 1
        used.add(file_name.lower())
        paths.append(export_csv(data, os.path.join(directory, file_name), delimiter, encoding))
    return paths

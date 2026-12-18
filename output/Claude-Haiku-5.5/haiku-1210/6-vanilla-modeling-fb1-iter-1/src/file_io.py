"""Excel/CSV 文件读取、元数据解析、预览与拆分导出。"""
import os
import re
import warnings

import pandas as pd

SUPPORTED_EXCEL_EXTS = (".xlsx", ".xls")
INVALID_SHEET_CHARS = re.compile(r"[\[\]:\*\?/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
MAX_SHEET_NAME_LENGTH = 31
MAX_FILE_NAME_LENGTH = 100


def check_excel_path(path):
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在: {path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXCEL_EXTS:
        raise ValueError("仅支持 .xlsx / .xls 格式的文件")


def list_sheets(path):
    """返回 Excel 文件中的全部工作表名称列表。"""
    check_excel_path(path)
    try:
        with pd.ExcelFile(path) as excel:
            return list(excel.sheet_names)
    except ImportError:
        raise ValueError("读取该 Excel 文件所需的组件不可用，请将文件另存为 .xlsx 格式")


def load_sheets(path, sheet_names):
    """读取指定的多个工作表，返回 {工作表名: DataFrame}。"""
    check_excel_path(path)
    result = {}
    try:
        with pd.ExcelFile(path) as excel:
            for name in sheet_names:
                if name not in excel.sheet_names:
                    raise ValueError(f"工作表不存在: {name}")
                result[name] = excel.parse(name)
    except ImportError:
        raise ValueError("读取该 Excel 文件所需的组件不可用，请将文件另存为 .xlsx 格式")
    return result


def _unique_name(base, used, max_len=None):
    """生成在 used（小写集合）中不重复的名称，并登记到 used。"""
    candidate = base if max_len is None else base[:max_len]
    counter = 1
    while candidate.lower() in used:
        suffix = f"_{counter}"
        stem = base if max_len is None else base[:max_len - len(suffix)]
        candidate = stem + suffix
        counter += 1
    used.add(candidate.lower())
    return candidate


def sanitize_sheet_name(value, used=None):
    """将字段取值转换为合法的 Excel 工作表名。"""
    used = set() if used is None else used
    text = INVALID_SHEET_CHARS.sub("_", str(value)).strip("'").strip()
    text = text or "Sheet"
    return _unique_name(text, used, MAX_SHEET_NAME_LENGTH)


def sanitize_filename(value, used=None):
    """将字段取值转换为合法的文件名（不含扩展名）。"""
    used = set() if used is None else used
    text = INVALID_FILE_CHARS.sub("_", str(value)).strip(" .")
    text = text or "file"
    return _unique_name(text, used, MAX_FILE_NAME_LENGTH)


def infer_field_type(series):
    """判断字段类型：数值型 / 日期型 / 分类型。"""
    if pd.api.types.is_bool_dtype(series):
        return "分类型"
    if pd.api.types.is_numeric_dtype(series):
        return "数值型"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期型"
    non_null = series.dropna()
    if non_null.empty:
        return "分类型"
    sample = non_null.astype(str).head(50)
    numeric_ratio = pd.to_numeric(sample, errors="coerce").notna().mean()
    if numeric_ratio >= 0.9:
        return "数值型"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "日期型"
    return "分类型"


def metadata_table(df):
    """返回字段元数据表：字段名、数据类型、缺失比例。"""
    rows = []
    for column in df.columns:
        series = df[column]
        rows.append({
            "字段名": str(column),
            "数据类型": infer_field_type(series),
            "缺失比例": round(float(series.isna().mean()), 4) if len(df) else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失比例"])


def preview_rows(df, n=10):
    """返回前 n 行数据。"""
    return df.head(n)


def split_by_field(df, field):
    """按字段取值拆分数据集，返回 {取值字符串: DataFrame}。"""
    if field not in df.columns:
        raise ValueError(f"字段不存在: {field}")
    groups = {}
    for key, part in df.groupby(field, dropna=False, sort=False):
        groups[str(key)] = part.reset_index(drop=True)
    if not groups:
        raise ValueError("数据为空，无法拆分")
    return groups


def export_split_excel(df, field, output_dir):
    """按字段取值拆分，每个取值输出一个独立 Excel 文件，工作表名使用合法的字段取值。"""
    groups = split_by_field(df, field)
    os.makedirs(output_dir, exist_ok=True)
    used_files = set()
    files = []
    for value, part in groups.items():
        file_name = sanitize_filename(value, used_files) + ".xlsx"
        path = os.path.join(output_dir, file_name)
        sheet = sanitize_sheet_name(value)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            part.to_excel(writer, sheet_name=sheet, index=False)
        files.append(path)
    return files


def export_csv(df, path, delimiter=",", encoding="utf-8"):
    """导出为 CSV 文件。"""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    df.to_csv(path, index=False, sep=delimiter, encoding=encoding)
    return path


def export_split_csv(df, field, output_dir, delimiter=",", encoding="utf-8"):
    """按字段取值拆分，批量导出为多个 CSV 文件。"""
    groups = split_by_field(df, field)
    os.makedirs(output_dir, exist_ok=True)
    used_files = set()
    files = []
    for value, part in groups.items():
        file_name = sanitize_filename(value, used_files) + ".csv"
        path = os.path.join(output_dir, file_name)
        export_csv(part, path, delimiter, encoding)
        files.append(path)
    return files

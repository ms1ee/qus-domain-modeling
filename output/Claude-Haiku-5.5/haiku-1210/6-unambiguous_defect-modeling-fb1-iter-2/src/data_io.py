"""Excel 数据读取、工作簿解析、字段元信息与映射表读取。"""
import os

import pandas as pd

from utils import SUPPORTED_EXTENSIONS, detect_field_type

XLRD_HINT = (
    "读取 .xls 文件需要 xlrd 库（本工具仅依赖 pandas、numpy、openpyxl），"
    "请将文件另存为 .xlsx 格式后重试。"
)


def validate_excel_path(path):
    """校验 Excel 文件路径，返回绝对路径。"""
    if not path:
        raise ValueError("文件路径不能为空。")
    path = os.path.abspath(os.path.expanduser(path))
    if not os.path.isfile(path):
        raise ValueError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return path


def get_workbook_info(path):
    """读取工作簿信息：文件格式、工作表名称与数量。"""
    path = validate_excel_path(path)
    ext = os.path.splitext(path)[1].lower()
    try:
        with pd.ExcelFile(path) as workbook:
            sheet_names = [str(name) for name in workbook.sheet_names]
    except ImportError as exc:
        raise ValueError(XLRD_HINT) from exc
    except Exception as exc:
        raise ValueError(f"无法解析工作簿：{exc}") from exc
    return {
        "file_path": path,
        "file_format": ext[1:],
        "sheet_names": sheet_names,
        "sheet_count": len(sheet_names),
    }


def read_sheet(path, sheet_name):
    """读取指定工作表为 DataFrame。"""
    try:
        df = pd.read_excel(path, sheet_name=sheet_name)
    except ImportError as exc:
        raise ValueError(XLRD_HINT) from exc
    except Exception as exc:
        raise ValueError(f"读取工作表「{sheet_name}」失败：{exc}") from exc
    df.columns = [str(c).strip() for c in df.columns]
    return df


def get_field_metadata(df):
    """返回每个字段的元信息列表：名称、数据类型、缺失比例、底层 dtype。"""
    total = len(df)
    metadata = []
    for column in df.columns:
        series = df[column]
        ratio = float(series.isna().sum() / total) if total else 0.0
        metadata.append({
            "name": str(column),
            "data_type": detect_field_type(series),
            "missing_ratio": ratio,
            "dtype": str(series.dtype),
        })
    return metadata


def read_mapping_table(path):
    """读取映射表：第一列为原值（键），第二列为新值（值），第一行为表头。"""
    if not path or not os.path.isfile(path):
        raise ValueError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            try:
                table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
            except UnicodeDecodeError:
                table = pd.read_csv(path, dtype=str, encoding="gbk")
        elif ext in SUPPORTED_EXTENSIONS:
            table = pd.read_excel(path, dtype=str)
        else:
            raise ValueError("映射表仅支持 .csv、.xlsx 或 .xls 格式。")
    except ImportError as exc:
        raise ValueError(XLRD_HINT) from exc
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：第一列为原值，第二列为新值。")
    mapping = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射条目。")
    return mapping

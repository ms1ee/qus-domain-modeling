"""数据导入与元数据解析模块：读取Excel文件、列出工作表、解析字段元数据。"""

import os

import pandas as pd

from analysis import get_field_metadata

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numerical": "数值", "text": "文本", "date": "日期"}


class DataImportError(Exception):
    """数据导入相关错误。"""


def validate_file_path(path):
    """校验文件路径与格式，返回绝对路径。"""
    cleaned = str(path).strip().strip('"').strip("'")
    if not cleaned:
        raise DataImportError("文件路径不能为空")
    if not os.path.isfile(cleaned):
        raise DataImportError(f"文件不存在：{cleaned}")
    ext = os.path.splitext(cleaned)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式的文件")
    return os.path.abspath(cleaned)


def list_sheet_names(path):
    """返回Excel文件中的全部工作表名称。"""
    try:
        excel = pd.ExcelFile(path)
        return list(excel.sheet_names)
    except ImportError as exc:
        raise DataImportError("读取该文件缺少必要的依赖库（.xls 格式需要 xlrd）") from exc
    except Exception as exc:
        raise DataImportError(f"无法读取Excel文件：{exc}") from exc


def load_sheets(path, sheet_names=None):
    """读取指定工作表（默认全部），返回 {工作表名: DataFrame}。"""
    names = list_sheet_names(path)
    targets = list(sheet_names) if sheet_names else names
    for name in targets:
        if name not in names:
            raise DataImportError(f"工作表不存在：{name}")
    try:
        excel = pd.ExcelFile(path)
        workbook = {}
        for name in targets:
            frame = excel.parse(name)
            frame.columns = [str(col) for col in frame.columns]
            workbook[name] = frame
        return workbook
    except Exception as exc:
        raise DataImportError(f"读取工作表失败：{exc}") from exc


def build_metadata_table(df):
    """生成字段元数据表（中文列名），用于展示。"""
    rows = []
    for meta in get_field_metadata(df):
        rows.append({
            "字段名": meta["name"],
            "数据类型": TYPE_LABELS.get(meta["dataType"], meta["dataType"]),
            "缺失比例": f"{meta['missingRatio']:.2%}",
            "唯一值数量": meta["distinctCount"],
            "是否分类字段": "是" if meta["isCategorical"] else "否",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失比例", "唯一值数量", "是否分类字段"])

"""Excel 文件读取与工作簿信息解析。"""
import os

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def check_extension(path):
    """校验文件扩展名，返回小写扩展名；不支持时抛出 ValueError。"""
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        shown = ext if ext else "无扩展名"
        raise ValueError(f"不支持的文件格式 '{shown}'，仅支持 .xlsx 和 .xls 文件。")
    return ext


def get_workbook_info(path):
    """解析工作簿信息：文件格式、工作表数量与名称。"""
    ext = check_extension(path)
    if not os.path.isfile(path):
        raise ValueError("文件不存在。")
    try:
        xls = pd.ExcelFile(path)
    except ImportError as exc:
        raise RuntimeError(
            "读取 .xls 文件需要 xlrd 库，当前环境不可用，请将文件另存为 .xlsx 格式后重试。"
        ) from exc
    try:
        names = [str(name) for name in xls.sheet_names]
    finally:
        xls.close()
    return {
        "filePath": os.path.abspath(path),
        "fileFormat": ext[1:],
        "sheetCount": len(names),
        "sheetNames": names,
    }


def read_sheets(path, sheet_names):
    """批量读取指定工作表，返回 {工作表名: DataFrame}。"""
    check_extension(path)
    result = {}
    xls = pd.ExcelFile(path)
    try:
        for name in sheet_names:
            frame = xls.parse(sheet_name=name)
            frame = frame.dropna(how="all").reset_index(drop=True)
            result[name] = frame
    finally:
        xls.close()
    return result

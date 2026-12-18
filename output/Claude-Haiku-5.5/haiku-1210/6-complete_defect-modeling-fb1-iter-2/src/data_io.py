"""数据读取、元数据解析、数据预览与工作簿写出。"""
import os
import re
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
NUMERIC_TYPE = "数值"
CATEGORICAL_TYPE = "分类"
DATE_TYPE = "日期"

_DATE_PATTERN = re.compile(r"\d{4}[-/.年]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}")


class DataIOError(Exception):
    """数据读写相关错误。"""


def check_excel_path(path):
    """检查 Excel 文件是否存在且格式受支持。"""
    if not os.path.isfile(path):
        raise DataIOError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise DataIOError("仅支持 .xlsx 或 .xls 格式的文件")


def _engine_for(path):
    return "xlrd" if os.path.splitext(path)[1].lower() == ".xls" else "openpyxl"


def list_worksheets(path):
    """返回 Excel 文件中所有工作表名称列表。"""
    check_excel_path(path)
    try:
        with pd.ExcelFile(path, engine=_engine_for(path)) as workbook:
            names = [str(name) for name in workbook.sheet_names]
    except ImportError as exc:
        raise DataIOError("读取 .xls 文件需要安装 xlrd 库") from exc
    except Exception as exc:
        raise DataIOError(f"无法读取文件：{exc}") from exc
    if not names:
        raise DataIOError("文件中没有工作表")
    return names


def read_worksheets(path, sheet_names):
    """读取指定工作表，返回 {工作表名: DataFrame}。"""
    check_excel_path(path)
    names = list(sheet_names)
    if not names:
        raise DataIOError("未选择任何工作表")
    try:
        raw = pd.read_excel(path, sheet_name=names, engine=_engine_for(path))
    except ImportError as exc:
        raise DataIOError("读取 .xls 文件需要安装 xlrd 库") from exc
    except Exception as exc:
        raise DataIOError(f"读取工作表失败：{exc}") from exc
    result = {}
    for name, frame in raw.items():
        frame.columns = [str(column).strip() for column in frame.columns]
        result[str(name)] = frame
    return result


def read_mapping_table(path):
    """读取映射表（首列为原值，第二列为替换值），返回字典。"""
    if not os.path.isfile(path):
        raise DataIOError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            try:
                frame = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
            except UnicodeDecodeError:
                frame = pd.read_csv(path, dtype=str, encoding="gbk")
        elif ext in SUPPORTED_EXTENSIONS:
            frame = pd.read_excel(path, dtype=str, engine=_engine_for(path))
        else:
            raise DataIOError("映射表仅支持 .xlsx/.xls/.csv 格式")
    except DataIOError:
        raise
    except Exception as exc:
        raise DataIOError(f"无法读取映射表：{exc}") from exc
    if frame.shape[1] < 2:
        raise DataIOError("映射表至少需要两列")
    frame = frame.iloc[:, :2].dropna()
    mapping = {str(key).strip(): str(value).strip()
               for key, value in zip(frame.iloc[:, 0], frame.iloc[:, 1])}
    if not mapping:
        raise DataIOError("映射表中没有有效的映射关系")
    return mapping


def classify_series(series):
    """判定字段类型：数值 / 分类 / 日期。"""
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE_TYPE
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL_TYPE
    if pd.api.types.is_numeric_dtype(series):
        return NUMERIC_TYPE
    sample = series.dropna().astype(str).head(50)
    if sample.empty:
        return CATEGORICAL_TYPE
    if sample.str.contains(_DATE_PATTERN, regex=True).mean() < 0.9:
        return CATEGORICAL_TYPE
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    return DATE_TYPE if parsed.notna().mean() >= 0.9 else CATEGORICAL_TYPE


def build_profile(df):
    """生成数据元数据表：字段名、数据类型、缺失数量与缺失比例。"""
    total = len(df)
    rows = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        rows.append({
            "字段名": str(column),
            "数据类型": classify_series(df[column]),
            "缺失数量": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数量", "缺失比例"])


def preview(df, n):
    """返回前 n 行数据预览。"""
    if n < 1:
        raise ValueError("预览行数必须为正整数")
    return df.head(n)


def write_workbook(sheets, path):
    """将 {工作表名: DataFrame} 写入 Excel 文件。"""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name, index=False)

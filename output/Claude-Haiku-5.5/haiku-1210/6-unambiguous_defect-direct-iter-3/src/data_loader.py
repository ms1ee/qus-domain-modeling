"""数据导入与元数据解析模块。"""
import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}
DATE_PARSE_THRESHOLD = 0.9
DATE_SAMPLE_SIZE = 200


class DataLoadError(Exception):
    """数据导入相关错误。"""


def validate_excel_path(path):
    """校验Excel文件路径及扩展名。"""
    if not path or not os.path.isfile(path):
        raise DataLoadError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataLoadError("仅支持 .xlsx 或 .xls 格式的文件")
    return path


def list_sheets(path):
    """返回Excel文件中的全部工作表名称列表。"""
    validate_excel_path(path)
    try:
        excel = pd.ExcelFile(path)
    except ImportError as exc:
        raise DataLoadError(
            f"缺少读取该格式所需的依赖库：{exc}（.xls 格式需要 xlrd 库）"
        ) from exc
    except Exception as exc:
        raise DataLoadError(f"无法读取文件：{exc}") from exc
    try:
        return list(excel.sheet_names)
    finally:
        excel.close()


def load_sheet(path, sheet_name):
    """读取单个工作表为DataFrame。"""
    validate_excel_path(path)
    try:
        return pd.read_excel(path, sheet_name=sheet_name)
    except ImportError as exc:
        raise DataLoadError(
            f"缺少读取该格式所需的依赖库：{exc}（.xls 格式需要 xlrd 库）"
        ) from exc
    except Exception as exc:
        raise DataLoadError(f"读取工作表 {sheet_name} 失败：{exc}") from exc


def load_sheets(path, sheet_names):
    """批量读取多个工作表，返回 {工作表名: DataFrame}。"""
    if not sheet_names:
        raise DataLoadError("未选择任何工作表")
    return {name: load_sheet(path, name) for name in sheet_names}


def detect_column_type(series):
    """识别字段类型：numerical / categorical / date。"""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    try:
        pd.to_numeric(non_null)
        return "numerical"
    except (ValueError, TypeError):
        pass
    sample = non_null.astype(str).head(DATE_SAMPLE_SIZE)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(sample, errors="coerce")
        except (ValueError, TypeError, OverflowError):
            return "categorical"
    if parsed.notna().mean() >= DATE_PARSE_THRESHOLD:
        return "date"
    return "categorical"


def get_metadata(df):
    """生成元数据表：字段名、存储类型、字段类别、缺失数量与缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段": str(col),
            "存储类型": str(series.dtype),
            "字段类别": TYPE_LABELS[detect_column_type(series)],
            "缺失数量": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(
        rows,
        columns=["字段", "存储类型", "字段类别", "缺失数量", "缺失比例"],
    )


def preview_data(df, n=5):
    """返回前 n 行数据预览。"""
    if not isinstance(n, int) or n <= 0:
        raise ValueError("预览行数必须为正整数")
    return df.head(n)

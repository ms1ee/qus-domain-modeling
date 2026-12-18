"""数据导入与元信息解析模块。"""
import os
import warnings

import pandas as pd

from .utils import AppError

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
NUMERIC = "数值型"
CATEGORICAL = "分类型"
DATE = "日期型"


def check_excel_file(path: str) -> None:
    """校验Excel文件路径与格式。"""
    if not path:
        raise AppError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise AppError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise AppError("不支持的文件格式，仅支持 .xlsx 与 .xls 文件。")


def list_sheet_names(path: str) -> list:
    """返回Excel文件中的全部工作表名称。"""
    check_excel_file(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise AppError("读取该文件所需的依赖缺失（.xls 需要 xlrd 库），请另存为 .xlsx 后重试。") from exc
    except Exception as exc:
        raise AppError(f"无法读取Excel文件：{exc}") from exc


def load_sheet(path: str, sheet_name: str) -> pd.DataFrame:
    """读取单个工作表。"""
    check_excel_file(path)
    try:
        return pd.read_excel(path, sheet_name=sheet_name)
    except ImportError as exc:
        raise AppError("读取该文件所需的依赖缺失（.xls 需要 xlrd 库），请另存为 .xlsx 后重试。") from exc
    except Exception as exc:
        raise AppError(f"读取工作表“{sheet_name}”失败：{exc}") from exc


def load_sheets(path: str, sheet_names: list) -> dict:
    """批量读取多个工作表，返回 {工作表名: DataFrame}。"""
    return {name: load_sheet(path, name) for name in sheet_names}


def infer_column_type(series: pd.Series) -> str:
    """判断字段类型：数值型 / 分类型 / 日期型。"""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    if pd.api.types.is_numeric_dtype(series):
        return NUMERIC
    sample = series.dropna().head(200)
    if sample.empty:
        return CATEGORICAL
    as_text = sample.astype(str).str.strip()
    numeric_ratio = pd.to_numeric(as_text, errors="coerce").notna().mean()
    if numeric_ratio >= 0.95:
        return NUMERIC
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(as_text, errors="coerce")
    if parsed.notna().mean() >= 0.8:
        return DATE
    return CATEGORICAL


def build_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """生成数据元信息表：字段名、数据类型、缺失数量与缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": infer_column_type(series),
            "存储类型": str(series.dtype),
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例(%)": round(missing / total * 100, 2) if total else 0.0,
        })
    return pd.DataFrame(
        rows,
        columns=["字段名", "数据类型", "存储类型", "非空数", "缺失数", "缺失比例(%)"],
    )


def preview(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """返回前 N 行数据预览。"""
    if n <= 0:
        raise AppError("预览行数必须为正整数。")
    return df.head(n)

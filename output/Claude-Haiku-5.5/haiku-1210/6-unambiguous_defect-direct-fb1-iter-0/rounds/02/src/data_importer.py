"""数据导入与元数据解析：工作簿读取、工作表识别、字段类型推断、缺失统计与预览。"""
import os
import warnings

import pandas as pd

from utils import try_numeric

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATE_RATIO = 0.9


def validate_excel_path(path):
    """校验 Excel 文件路径，返回绝对路径。"""
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path)


def list_sheet_names(path):
    """返回工作簿中的所有工作表名称。"""
    try:
        with pd.ExcelFile(path) as xf:
            return list(xf.sheet_names)
    except ImportError as exc:
        raise RuntimeError("读取该文件需要额外依赖（.xls 需要 xlrd 库），请安装该库或另存为 .xlsx 格式。") from exc
    except ValueError as exc:
        raise ValueError(f"无法解析该 Excel 文件：{exc}") from exc


def read_sheets(path, sheet_names):
    """读取指定工作表，返回 {工作表名: DataFrame}。列名统一转为去除首尾空格的字符串。"""
    result = {}
    with pd.ExcelFile(path) as xf:
        for name in sheet_names:
            df = xf.parse(name)
            df.columns = [str(c).strip() for c in df.columns]
            result[name] = df
    return result


def infer_column_type(series):
    """推断字段类型：数值型 / 分类型 / 日期型。"""
    if pd.api.types.is_bool_dtype(series):
        return "分类型"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期型"
    if pd.api.types.is_numeric_dtype(series):
        return "数值型"
    non_null = series.dropna()
    if non_null.empty:
        return "分类型"
    if try_numeric(non_null) is not None:
        return "数值型"
    sample = non_null.astype(str).head(500)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= DATE_RATIO:
        return "日期型"
    return "分类型"


def get_metadata(df):
    """生成元数据表：字段名、数据类型、缺失数量、缺失比例、唯一值数量。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": infer_column_type(series),
            "缺失数量": missing,
            "缺失比例": f"{missing / total:.2%}" if total else "0.00%",
            "唯一值数量": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数量", "缺失比例", "唯一值数量"])

"""Excel 数据导入与元数据解析模块。"""

import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


def normalize_path(path):
    """去除首尾引号与空白，并转换为绝对路径。"""
    text = str(path).strip().strip('"').strip("'")
    return os.path.abspath(os.path.expanduser(text))


def validate_excel_path(path):
    """校验 Excel 文件路径是否存在且格式受支持，返回绝对路径。"""
    full_path = normalize_path(path)
    if not os.path.isfile(full_path):
        raise FileNotFoundError(f"文件不存在：{full_path}")
    if os.path.splitext(full_path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return full_path


def list_sheet_names(path):
    """自动识别 Excel 文件中的工作表名称列表。"""
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise ValueError("读取该文件缺少必要依赖（读取 .xls 需要安装 xlrd 库）。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取Excel文件：{exc}") from exc


def read_sheets(path, sheet_names):
    """读取指定的一个或多个工作表，返回 {工作表名: DataFrame}。"""
    frames = {}
    try:
        with pd.ExcelFile(path) as workbook:
            available = list(workbook.sheet_names)
            for name in sheet_names:
                if name not in available:
                    raise ValueError(f"工作表不存在：{name}")
                frames[name] = workbook.parse(sheet_name=name)
    except ValueError:
        raise
    except ImportError as exc:
        raise ValueError("读取该文件缺少必要依赖（读取 .xls 需要安装 xlrd 库）。") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表失败：{exc}") from exc
    return frames


def infer_field_type(series):
    """推断字段类型：numerical（数值型）、date（日期型）或 categorical（分类型）。"""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    sample = non_null.head(200)
    try:
        pd.to_numeric(sample, errors="raise")
        return "numerical"
    except (ValueError, TypeError):
        pass
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            pd.to_datetime(sample.astype(str), errors="raise")
        return "date"
    except (ValueError, TypeError, OverflowError):
        pass
    return "categorical"


def build_metadata(df):
    """生成元数据表：字段名、数据类型、缺失数与缺失比例。"""
    total = len(df)
    rows = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        ratio = missing / total if total else 0.0
        rows.append({
            "字段名": str(column),
            "数据类型": TYPE_LABELS[infer_field_type(df[column])],
            "缺失数": missing,
            "缺失比例": f"{ratio:.2%}",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数", "缺失比例"])


def preview_data(df, n=5):
    """返回前 n 行数据用于预览。"""
    return df.head(max(int(n), 0))

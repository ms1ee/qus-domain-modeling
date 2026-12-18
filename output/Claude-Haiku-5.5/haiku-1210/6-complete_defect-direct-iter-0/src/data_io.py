"""Excel 数据导入与元数据解析模块。"""

import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_NUMERICAL = "numerical"
TYPE_CATEGORICAL = "categorical"
TYPE_DATE = "date"
TYPE_LABELS = {
    TYPE_NUMERICAL: "数值型",
    TYPE_CATEGORICAL: "分类型",
    TYPE_DATE: "日期型",
}
DATE_PARSE_THRESHOLD = 0.9
SAMPLE_SIZE = 200


class DataImportError(Exception):
    """数据导入过程中的错误。"""


def validate_file(path):
    """校验文件是否存在且为受支持的 Excel 格式。"""
    if not path or not os.path.isfile(path):
        raise DataImportError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式的文件。")


def engine_for(path):
    """根据文件扩展名选择 pandas 读取引擎。"""
    return "openpyxl" if path.lower().endswith(".xlsx") else "xlrd"


def list_sheets(path):
    """返回 Excel 文件中的全部工作表名称。"""
    validate_file(path)
    try:
        with pd.ExcelFile(path, engine=engine_for(path)) as excel:
            return list(excel.sheet_names)
    except ImportError as exc:
        raise DataImportError("读取 .xls 文件需要安装 xlrd 库。") from exc
    except Exception as exc:
        raise DataImportError(f"无法读取文件：{exc}") from exc


def load_sheets(path, sheet_names):
    """读取指定的一个或多个工作表，返回 {工作表名: DataFrame}。"""
    validate_file(path)
    if not sheet_names:
        raise DataImportError("请至少选择一个工作表。")
    available = list_sheets(path)
    missing = [name for name in sheet_names if name not in available]
    if missing:
        raise DataImportError("工作表不存在：" + "、".join(str(n) for n in missing))
    result = {}
    for name in sheet_names:
        try:
            result[name] = pd.read_excel(path, sheet_name=name, engine=engine_for(path))
        except ImportError as exc:
            raise DataImportError("读取 .xls 文件需要安装 xlrd 库。") from exc
        except Exception as exc:
            raise DataImportError(f"读取工作表 {name} 失败：{exc}") from exc
    return result


def as_numeric(series):
    """尝试将序列转换为数值序列。

    若序列本身为数值类型则原样返回；若字符串等内容可完整转换为数值则返回转换结果；
    否则（含布尔、日期类型）返回 None。
    """
    if pd.api.types.is_bool_dtype(series):
        return None
    if pd.api.types.is_datetime64_any_dtype(series) or pd.api.types.is_timedelta64_dtype(series):
        return None
    if pd.api.types.is_numeric_dtype(series):
        return series
    converted = pd.to_numeric(series, errors="coerce")
    if int(converted.isna().sum()) > int(series.isna().sum()):
        return None
    return converted


def infer_column_type(series):
    """推断字段类型：numerical / categorical / date。"""
    if pd.api.types.is_bool_dtype(series):
        return TYPE_CATEGORICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return TYPE_DATE
    if pd.api.types.is_numeric_dtype(series):
        return TYPE_NUMERICAL
    non_null = series.dropna()
    if non_null.empty:
        return TYPE_CATEGORICAL
    if as_numeric(non_null) is not None:
        return TYPE_NUMERICAL
    sample = non_null.astype(str).head(SAMPLE_SIZE)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= DATE_PARSE_THRESHOLD:
        return TYPE_DATE
    return TYPE_CATEGORICAL


def build_metadata(df):
    """生成字段元数据表：字段名、数据类型、非空数、缺失数、缺失比例。"""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        missing = int(series.isna().sum())
        ratio = missing / total if total else 0.0
        rows.append({
            "字段名": str(column),
            "数据类型": TYPE_LABELS[infer_column_type(series)],
            "非空记录数": total - missing,
            "缺失数": missing,
            "缺失比例": f"{ratio:.2%}",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空记录数", "缺失数", "缺失比例"])


def preview(df, n=5):
    """返回前 n 行数据。"""
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)

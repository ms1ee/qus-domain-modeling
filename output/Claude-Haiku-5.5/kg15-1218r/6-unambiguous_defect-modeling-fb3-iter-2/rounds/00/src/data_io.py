"""Excel/CSV import, metadata parsing and data preview utilities."""

import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = {".xlsx": "xlsx", ".xls": "xls"}
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


def check_excel_path(path):
    """Validate an Excel file path and return its format ('xlsx' or 'xls')."""
    if not path or not os.path.isfile(path):
        raise ValueError("文件不存在，请检查路径后重新输入。")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return SUPPORTED_EXTENSIONS[ext]


def list_worksheets(path):
    """Return the list of worksheet names contained in an Excel file."""
    check_excel_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise RuntimeError("读取 .xls 文件需要安装 xlrd 库。") from exc
    except Exception as exc:
        raise ValueError(f"无法打开文件：{exc}") from exc


def read_worksheet(path, sheet_name):
    """Read one worksheet (by name or index) into a DataFrame."""
    check_excel_path(path)
    try:
        return pd.read_excel(path, sheet_name=sheet_name)
    except ImportError as exc:
        raise RuntimeError("读取 .xls 文件需要安装 xlrd 库。") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表 '{sheet_name}' 失败：{exc}") from exc


def read_worksheets(path, sheet_names):
    """Read several worksheets; returns dict sheet name -> DataFrame."""
    return {name: read_worksheet(path, name) for name in sheet_names}


def read_csv_file(path, **kwargs):
    """Read a CSV file trying UTF-8 (with BOM) first and GBK as fallback."""
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, encoding=encoding, **kwargs)
        except UnicodeDecodeError:
            continue
        except Exception as exc:
            raise ValueError(f"读取 CSV 文件失败：{exc}") from exc
    raise ValueError("无法识别 CSV 文件编码（支持 UTF-8 与 GBK）。")


def load_table(path):
    """Load a CSV file or the first worksheet of an Excel file."""
    if not path or not os.path.isfile(path):
        raise ValueError("文件不存在，请检查路径。")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        return read_csv_file(path)
    if ext in SUPPORTED_EXTENSIONS:
        return read_worksheet(path, 0)
    raise ValueError("仅支持 .csv、.xlsx 或 .xls 文件。")


def infer_field_type(series):
    """Infer the field type: 'numerical', 'categorical' or 'date'."""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    numeric = pd.to_numeric(non_null, errors="coerce")
    if numeric.notna().all():
        return "numerical"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(non_null.astype(str), errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "date"
    return "categorical"


def field_types(df):
    """Return dict field name -> inferred type."""
    return {column: infer_field_type(df[column]) for column in df.columns}


def metadata_table(df):
    """Build the metadata table: field name, data type, missing value proportion."""
    rows = []
    for column in df.columns:
        kind = infer_field_type(df[column])
        rows.append({
            "字段名": str(column),
            "数据类型": TYPE_LABELS[kind],
            "缺失比例": round(float(df[column].isna().mean()), 4),
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失比例"])


def preview(df, rows):
    """Return the first `rows` rows of the DataFrame."""
    return df.head(rows)

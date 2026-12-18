"""Excel import, data metadata parsing, and shared sheet-name helpers."""
import os
import re
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")

NUMERIC = "数值型"
CATEGORICAL = "分类型"
DATE = "日期型"

INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
DATE_SEPARATOR_PATTERN = r"[-/年.:]"


class DataIOError(Exception):
    """Raised when a file cannot be read."""


def validate_file_path(path):
    """Check that the path points to an existing .xlsx/.xls file."""
    if not path:
        raise DataIOError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise DataIOError(f"文件不存在: {path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise DataIOError("仅支持 .xlsx 或 .xls 格式的文件。")
    return path


def _engine_for(path):
    return "openpyxl" if path.lower().endswith(".xlsx") else None


def list_sheets(path):
    """Return the list of worksheet names in an Excel file."""
    validate_file_path(path)
    try:
        with pd.ExcelFile(path, engine=_engine_for(path)) as xls:
            names = list(xls.sheet_names)
    except ImportError as exc:
        raise DataIOError(f"缺少读取该格式所需的依赖库: {exc}") from exc
    except Exception as exc:
        raise DataIOError(f"无法读取Excel文件: {exc}") from exc
    if not names:
        raise DataIOError("该文件中没有工作表。")
    return names


def read_sheet(path, sheet_name):
    """Read one worksheet into a DataFrame, dropping fully empty rows/columns."""
    validate_file_path(path)
    try:
        df = pd.read_excel(path, sheet_name=sheet_name, engine=_engine_for(path))
    except ImportError as exc:
        raise DataIOError(f"缺少读取该格式所需的依赖库: {exc}") from exc
    except Exception as exc:
        raise DataIOError(f"读取工作表 '{sheet_name}' 失败: {exc}") from exc
    df = df.dropna(how="all").dropna(axis=1, how="all")
    df.columns = [str(c) for c in df.columns]
    return df.reset_index(drop=True)


def read_sheets(path, sheet_names):
    """Read several worksheets; returns dict name -> DataFrame (in given order)."""
    return {name: read_sheet(path, name) for name in sheet_names}


def is_numeric_series(series):
    """True for numeric dtypes (booleans are treated as categorical)."""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def classify_column(series):
    """Classify a column as 数值型 / 分类型 / 日期型."""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    if is_numeric_series(series):
        return NUMERIC
    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL
    sample = non_null.head(200).astype(str).str.strip()
    if sample.str.contains(DATE_SEPARATOR_PATTERN, regex=True).mean() < 0.9:
        return CATEGORICAL
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(sample, errors="coerce")
        except (ValueError, TypeError, OverflowError):
            return CATEGORICAL
    return DATE if parsed.notna().mean() >= 0.9 else CATEGORICAL


def get_metadata(df):
    """Return a DataFrame describing each field: type, missing count and ratio."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": col,
            "数据类型": classify_column(series),
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
            "唯一值数": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空数", "缺失数", "缺失比例", "唯一值数"])


def make_sheet_name(value):
    """Turn an arbitrary value into a legal Excel worksheet name (<=31 chars)."""
    text = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not text:
        text = "Sheet"
    if text.lower() == "history":
        text += "_"
    return text[:31]


def unique_sheet_name(value, used):
    """Return a legal, case-insensitively unique sheet name and register it in `used`."""
    base = make_sheet_name(value)
    candidate = base
    index = 1
    lowered = {name.lower() for name in used}
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = base[:31 - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate

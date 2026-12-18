"""Excel import, worksheet discovery, field classification and metadata reporting."""
import os
import warnings
from datetime import datetime

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
NUMERIC_MIN_RATIO = 0.95
DATE_MIN_RATIO = 0.9
TYPE_NAMES = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


class DataImportError(ValueError):
    """Raised when a workbook cannot be read. The message is in Chinese."""


def safe_ratio(part, whole) -> float:
    """Return part / whole, or 0.0 when whole is zero."""
    return float(part) / float(whole) if whole else 0.0


def get_excel_format(file_path: str) -> str:
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".xlsx":
        return "xlsx"
    if ext == ".xls":
        return "xls"
    raise DataImportError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_worksheets(file_path: str) -> list:
    """Return the names of all worksheets in the workbook."""
    get_excel_format(file_path)
    try:
        with pd.ExcelFile(file_path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise DataImportError(
            "读取 .xls 文件需要 xlrd 库，当前环境不可用，请将文件另存为 .xlsx 后重试。"
        ) from exc
    except Exception as exc:
        raise DataImportError(f"无法读取文件：{exc}") from exc


def load_worksheets(file_path: str, sheet_names=None) -> dict:
    """Load the selected worksheets (all when sheet_names is empty) into DataFrames."""
    available = list_worksheets(file_path)
    targets = list(sheet_names) if sheet_names else available
    unknown = [s for s in targets if s not in available]
    if unknown:
        raise DataImportError(f"工作表不存在：{'、'.join(unknown)}")
    try:
        frames = pd.read_excel(file_path, sheet_name=targets)
    except ImportError as exc:
        raise DataImportError("读取工作表失败：缺少必要的读取库（.xls 需要 xlrd）。") from exc
    except Exception as exc:
        raise DataImportError(f"读取工作表失败：{exc}") from exc
    return {name: frames[name] for name in targets}


def as_numeric(series: pd.Series) -> pd.Series:
    """Convert a series to float values, coercing invalid entries to NaN."""
    return pd.to_numeric(series, errors="coerce").astype("float64")


def _parse_dates(series: pd.Series) -> pd.Series:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return pd.to_datetime(series, errors="coerce", format="mixed")
        except (TypeError, ValueError):
            return pd.to_datetime(series, errors="coerce")


def classify_field(series: pd.Series) -> str:
    """Classify a field as 'numerical', 'categorical' or 'date'."""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    sample = non_null.head(500)
    numeric = pd.to_numeric(sample, errors="coerce")
    if numeric.notna().mean() >= NUMERIC_MIN_RATIO:
        return "numerical"
    parsed = _parse_dates(sample.astype(str))
    if parsed.notna().mean() >= DATE_MIN_RATIO:
        return "date"
    return "categorical"


def build_metadata_report(df: pd.DataFrame) -> dict:
    """Build a metadata report: field names, data types and missing value proportions."""
    fields = []
    row_count = len(df)
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        fields.append({
            "name": str(col),
            "dataType": classify_field(series),
            "missingCount": missing,
            "missingRatio": safe_ratio(missing, row_count),
        })
    total_missing = int(df.isna().sum().sum())
    return {
        "generatedAt": datetime.now(),
        "rowCount": row_count,
        "columnCount": int(df.shape[1]),
        "missingValueProportion": safe_ratio(total_missing, df.size),
        "fields": fields,
    }


def format_metadata_report(report: dict) -> str:
    """Render a metadata report as Chinese text."""
    lines = [
        f"生成时间：{report['generatedAt']:%Y-%m-%d %H:%M:%S}",
        f"记录数：{report['rowCount']}    字段数：{report['columnCount']}",
        f"整体缺失值比例：{report['missingValueProportion']:.2%}",
        "",
        f"{'字段名':<20}{'数据类型':<10}{'缺失数':<10}缺失比例",
    ]
    for f in report["fields"]:
        lines.append(
            f"{f['name']:<20}{TYPE_NAMES.get(f['dataType'], f['dataType']):<10}"
            f"{f['missingCount']:<10}{f['missingRatio']:.2%}"
        )
    return "\n".join(lines)


def preview_rows(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """Return the first n rows of the data."""
    return df.head(n)

"""Excel/CSV input-output: worksheet listing, loading, metadata, preview, splitting and export."""
import pandas as pd

from utils import infer_data_type, sanitize_sheet_name


def list_worksheets(file_path: str) -> list:
    """Return the worksheet names contained in an Excel workbook."""
    with pd.ExcelFile(file_path) as workbook:
        return list(workbook.sheet_names)


def load_worksheet(file_path: str, sheet_name: str) -> pd.DataFrame:
    """Load one worksheet into a DataFrame, removing fully blank rows."""
    df = pd.read_excel(file_path, sheet_name=sheet_name)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(how="all").reset_index(drop=True)
    return df


def parse_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Return field name, inferred data type, missing count and missing rate for each field."""
    total = len(df)
    rows = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        rate = missing / total if total else 0.0
        rows.append({
            "字段名": column,
            "数据类型": infer_data_type(df[column]),
            "缺失数": missing,
            "缺失率": f"{rate:.2%}",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数", "缺失率"])


def preview_rows(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """Return the first n rows of the dataset."""
    return df.head(n)


def split_by_field(df: pd.DataFrame, field: str) -> dict:
    """Split a dataset into groups by the values of a categorical field.
    Missing values are grouped under '缺失值'."""
    keys = df[field].where(df[field].notna(), "缺失值").astype(str)
    groups = {}
    for key in sorted(keys.unique()):
        groups[key] = df[keys == key].reset_index(drop=True)
    return groups


def export_csv(df: pd.DataFrame, path: str, delimiter: str = ",", encoding: str = "utf-8-sig") -> str:
    """Write a DataFrame to a CSV file with the given delimiter and encoding."""
    df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    return path


def export_excel_groups(groups: dict, path: str) -> str:
    """Write each group as an independent worksheet of one Excel file.
    Group keys are converted to legal, unique worksheet names."""
    if not groups:
        raise ValueError("没有可导出的数据。")
    used = set()
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for key, frame in groups.items():
            sheet_name = sanitize_sheet_name(key, used)
            frame.to_excel(writer, sheet_name=sheet_name, index=False)
    return path

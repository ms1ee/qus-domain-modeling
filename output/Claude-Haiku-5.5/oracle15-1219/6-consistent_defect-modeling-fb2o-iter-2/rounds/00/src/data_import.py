"""数据导入与元数据解析模块。"""

import os
import re
import warnings
from dataclasses import dataclass, field
from typing import Dict, List

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
CATEGORICAL_MAX_DISTINCT = 10

DATA_TYPE_LABELS = {"numerical": "数值型", "text": "文本型", "date": "日期型"}

_DATE_PATTERN = re.compile(
    r"\d{4}[-/.]\d{1,2}([-/.]\d{1,2})?"
    r"|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}"
    r"|\d{4}年\d{1,2}月"
)


@dataclass
class Workbook:
    file_path: str
    file_name: str
    format: str
    sheet_names: List[str]
    sheets: Dict[str, pd.DataFrame] = field(default_factory=dict)

    @property
    def sheet_count(self) -> int:
        return len(self.sheet_names)


def _engine_for(ext: str):
    return "openpyxl" if ext == ".xlsx" else None


def open_workbook(file_path: str) -> Workbook:
    """打开 Excel 文件并识别工作表数量与名称（不加载数据）。"""
    path = os.path.abspath(file_path.strip().strip('"'))
    if not os.path.isfile(path):
        raise ValueError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    try:
        with pd.ExcelFile(path, engine=_engine_for(ext)) as xls:
            names = list(xls.sheet_names)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取文件，请确认文件未损坏：{exc}") from exc
    if not names:
        raise ValueError("文件中没有工作表。")
    return Workbook(file_path=path, file_name=os.path.basename(path),
                    format=ext[1:], sheet_names=names)


def _clean_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.dropna(how="all").dropna(axis=1, how="all").reset_index(drop=True)
    names: List[str] = []
    seen: Dict[str, int] = {}
    for col in df.columns:
        base = str(col).strip() or "未命名字段"
        count = seen.get(base, 0)
        names.append(base if count == 0 else f"{base}_{count}")
        seen[base] = count + 1
    df = df.copy()
    df.columns = names
    return df


def load_sheets(workbook: Workbook, sheet_names: List[str] = None) -> Dict[str, pd.DataFrame]:
    """加载指定的工作表（默认全部），结果保存在 workbook.sheets 中。"""
    names = list(sheet_names) if sheet_names else list(workbook.sheet_names)
    engine = _engine_for("." + workbook.format)
    for name in names:
        if name not in workbook.sheet_names:
            raise ValueError(f"工作表不存在：{name}")
        try:
            raw = pd.read_excel(workbook.file_path, sheet_name=name, engine=engine)
        except ImportError as exc:
            raise ImportError("读取 .xls 文件需要安装 xlrd 库。") from exc
        except Exception as exc:
            raise ValueError(f"读取工作表 '{name}' 失败：{exc}") from exc
        workbook.sheets[name] = _clean_columns(raw)
    return {name: workbook.sheets[name] for name in names}


def _looks_like_date(non_null: pd.Series) -> bool:
    if non_null.empty:
        return False
    sample = non_null.astype(str).head(20)
    if not all(_DATE_PATTERN.search(value) for value in sample):
        return False
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            pd.to_datetime(sample, errors="raise")
        return True
    except (ValueError, TypeError, OverflowError):
        return False


def classify_field(series: pd.Series) -> dict:
    """识别字段的数据类型、是否分类、唯一值数量与缺失比例。"""
    total = len(series)
    missing = float(series.isna().mean()) if total else 0.0
    non_null = series.dropna()
    distinct = int(non_null.nunique())
    if pd.api.types.is_datetime64_any_dtype(series):
        data_type, categorical = "date", False
    elif pd.api.types.is_bool_dtype(series):
        data_type, categorical = "text", False
    elif pd.api.types.is_numeric_dtype(series):
        data_type = "numerical"
        categorical = distinct <= CATEGORICAL_MAX_DISTINCT
    elif _looks_like_date(non_null):
        data_type, categorical = "date", False
    else:
        data_type, categorical = "text", False
    return {
        "dataType": data_type,
        "isCategorical": bool(categorical),
        "distinctCount": distinct,
        "missingProportion": missing,
    }


def get_field_metadata(df: pd.DataFrame) -> List[dict]:
    """返回每个字段的元数据列表。"""
    result = []
    for name in df.columns:
        info = classify_field(df[name])
        info["name"] = str(name)
        result.append(info)
    return result


def metadata_table(df: pd.DataFrame) -> pd.DataFrame:
    """以中文表格形式返回字段元数据。"""
    rows = []
    for meta in get_field_metadata(df):
        rows.append({
            "字段名": meta["name"],
            "数据类型": DATA_TYPE_LABELS[meta["dataType"]],
            "是否分类": "是" if meta["isCategorical"] else "否",
            "唯一值数量": meta["distinctCount"],
            "缺失比例": f"{meta['missingProportion']:.2%}",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "是否分类", "唯一值数量", "缺失比例"])


def preview(df: pd.DataFrame, rows: int = 10) -> pd.DataFrame:
    """返回前 N 行数据预览。"""
    return df.head(rows)

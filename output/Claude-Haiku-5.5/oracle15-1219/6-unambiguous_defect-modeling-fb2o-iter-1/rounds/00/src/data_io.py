"""数据导入：工作簿解析、工作表读取、数据类型推断与元数据生成。"""
from __future__ import annotations

import re
import warnings
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import pandas as pd

from validators import ValidationError

SUPPORTED_SUFFIXES = (".xlsx", ".xls")
DATA_TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}
TYPE_SAMPLE_SIZE = 300


@dataclass
class WorkbookInfo:
    file_name: str
    file_path: str
    format: str
    worksheet_count: int
    sheet_names: List[str]


@dataclass
class Dataset:
    name: str
    df: pd.DataFrame
    imported_at: datetime = field(default_factory=datetime.now)

    @property
    def row_count(self) -> int:
        return int(self.df.shape[0])

    @property
    def column_count(self) -> int:
        return int(self.df.shape[1])


def open_workbook(file_path: str) -> WorkbookInfo:
    """打开 Excel 工作簿，识别工作表数量与名称。"""
    path = Path(file_path)
    if path.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ValidationError("仅支持 .xlsx 或 .xls 格式的文件")
    if not path.is_file():
        raise ValidationError("文件不存在")
    try:
        with pd.ExcelFile(path) as excel:
            sheet_names = [str(name) for name in excel.sheet_names]
    except ImportError as exc:
        raise ValidationError("缺少读取该格式所需的依赖库（读取 .xls 需要 xlrd）") from exc
    except Exception as exc:
        raise ValidationError(f"无法打开工作簿：{exc}") from exc
    if not sheet_names:
        raise ValidationError("该工作簿不包含任何工作表")
    return WorkbookInfo(
        file_name=path.stem,
        file_path=str(path),
        format=path.suffix.lower().lstrip("."),
        worksheet_count=len(sheet_names),
        sheet_names=sheet_names,
    )


def read_worksheet(info: WorkbookInfo, sheet_name: str) -> pd.DataFrame:
    """读取指定工作表为 DataFrame，列名统一转为字符串。"""
    try:
        df = pd.read_excel(info.file_path, sheet_name=sheet_name)
    except ImportError as exc:
        raise ValidationError("缺少读取该格式所需的依赖库（读取 .xls 需要 xlrd）") from exc
    except Exception as exc:
        raise ValidationError(f"读取工作表“{sheet_name}”失败：{exc}") from exc
    df.columns = [str(c) for c in df.columns]
    return df


def parse_sheet_selection(raw: str, sheet_names: List[str]) -> List[str]:
    """解析工作表选择：序号（逗号分隔）或 all（批量导入全部工作表）。"""
    text = raw.strip().lower()
    if text == "all":
        return list(sheet_names)
    result: List[str] = []
    for token in re.split(r"[,，]", text):
        token = token.strip()
        if not token.isdigit():
            raise ValidationError("请输入工作表序号（如 1 或 1,2），或输入 all 批量导入")
        idx = int(token)
        if not 1 <= idx <= len(sheet_names):
            raise ValidationError(f"工作表序号应在 1 到 {len(sheet_names)} 之间")
        if sheet_names[idx - 1] not in result:
            result.append(sheet_names[idx - 1])
    if not result:
        raise ValidationError("未选择任何工作表")
    return result


def _sample_text(series: pd.Series) -> pd.Series:
    return series.dropna().head(TYPE_SAMPLE_SIZE).map(lambda v: str(v).strip())


def _looks_numeric(series: pd.Series) -> bool:
    sample = _sample_text(series)
    if sample.empty:
        return False
    converted = pd.to_numeric(sample, errors="coerce")
    return bool(converted.notna().mean() >= 0.95)


def _looks_date(series: pd.Series) -> bool:
    sample = _sample_text(series)
    if sample.empty:
        return False
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(sample, errors="coerce")
        except Exception:
            return False
    return bool(parsed.notna().mean() >= 0.8)


def to_numeric_series(series: pd.Series) -> Optional[pd.Series]:
    """若字段可视为数值型，返回数值序列；否则返回 None。布尔字段不视为数值。"""
    if pd.api.types.is_bool_dtype(series):
        return None
    if pd.api.types.is_numeric_dtype(series):
        return series
    if pd.api.types.is_datetime64_any_dtype(series):
        return None
    if _looks_numeric(series):
        cleaned = series.map(lambda v: v.strip() if isinstance(v, str) else v)
        return pd.to_numeric(cleaned, errors="coerce")
    return None


def infer_data_type(series: pd.Series) -> str:
    """推断字段类型：numerical（数值型）、date（日期型）、categorical（分类型）。"""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if series.dropna().empty:
        return "categorical"
    if _looks_numeric(series):
        return "numerical"
    if _looks_date(series):
        return "date"
    return "categorical"


def build_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """生成字段元数据：字段名、数据类型、缺失率。"""
    total = len(df)
    rows = []
    for column in df.columns:
        missing_rate = float(df[column].isna().mean()) if total else 0.0
        rows.append({
            "字段": column,
            "数据类型": DATA_TYPE_LABELS[infer_data_type(df[column])],
            "缺失率": f"{missing_rate * 100:.2f}%",
        })
    return pd.DataFrame(rows, columns=["字段", "数据类型", "缺失率"])

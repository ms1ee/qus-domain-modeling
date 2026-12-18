"""数据导入模块：工作簿打开、工作表选择与读取、数据类型推断、元数据与预览。"""

import os
import re
import warnings
from dataclasses import dataclass, field
from typing import List

import pandas as pd

from analysis import to_numeric_series
from cli_utils import ValidationError

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


@dataclass
class WorkbookInfo:
    file_path: str
    file_format: str
    worksheet_count: int
    sheet_names: List[str] = field(default_factory=list)


def open_workbook(path: str) -> WorkbookInfo:
    """打开 Excel 工作簿并识别工作表数量与名称。"""
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValidationError("仅支持 .xlsx 或 .xls 格式的文件。")
    xls = None
    try:
        xls = pd.ExcelFile(path)
        names = [str(n) for n in xls.sheet_names]
    except ImportError as exc:
        raise ValidationError(f"读取该格式需要额外依赖库：{exc}")
    except Exception as exc:
        raise ValidationError(f"无法打开工作簿：{exc}")
    finally:
        if xls is not None:
            xls.close()
    if not names:
        raise ValidationError("工作簿中没有工作表。")
    return WorkbookInfo(os.path.abspath(path), ext.lstrip("."), len(names), names)


def resolve_sheet_selection(info: WorkbookInfo, raw: str) -> list:
    """解析工作表选择输入：编号、名称、逗号分隔列表或 all。"""
    raw = raw.strip()
    names = info.sheet_names
    if not raw:
        raise ValidationError("请输入工作表选择内容。")
    if raw.lower() == "all":
        return list(names)
    selected = []
    for token in re.split(r"[,，]", raw):
        token = token.strip()
        if not token:
            continue
        if token in names:
            name = token
        elif token.isdigit():
            idx = int(token)
            if not 1 <= idx <= len(names):
                raise ValidationError(f"工作表编号 {idx} 超出范围（1-{len(names)}）。")
            name = names[idx - 1]
        else:
            raise ValidationError(f"工作表「{token}」不存在。")
        if name not in selected:
            selected.append(name)
    if not selected:
        raise ValidationError("请输入有效的工作表选择内容。")
    return selected


def read_worksheet(info: WorkbookInfo, sheet_name: str) -> pd.DataFrame:
    """读取指定工作表，去除全空行并规范列名。"""
    try:
        df = pd.read_excel(info.file_path, sheet_name=sheet_name)
    except Exception as exc:
        raise ValidationError(f"读取工作表「{sheet_name}」失败：{exc}")
    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(how="all").reset_index(drop=True)
    if df.shape[1] == 0:
        raise ValidationError(f"工作表「{sheet_name}」为空。")
    return df


def infer_data_type(series: pd.Series) -> str:
    """推断字段类型：numerical / categorical / date。"""
    valid = series.dropna()
    if valid.empty:
        return "categorical"
    if pd.api.types.is_bool_dtype(valid):
        return "categorical"
    if pd.api.types.is_datetime64_any_dtype(valid):
        return "date"
    if to_numeric_series(series) is not None:
        return "numerical"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(valid.astype(str), errors="raise")
        if parsed.notna().all():
            return "date"
    except (ValueError, TypeError, OverflowError):
        pass
    return "categorical"


def build_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """生成元数据表：字段名、数据类型、缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = float(df[col].isna().mean()) if total else 0.0
        rows.append({
            "字段名": col,
            "数据类型": TYPE_LABELS[infer_data_type(df[col])],
            "缺失比例": f"{missing * 100:.2f}%",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失比例"])


def preview(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """返回前 n 行数据用于预览。"""
    return df.head(n)

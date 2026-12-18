"""Excel import: worksheet discovery and reading."""
import os
from dataclasses import dataclass, field
from typing import Dict, List

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


@dataclass
class Worksheet:
    name: str
    index: int


@dataclass
class ExcelFile:
    file_path: str
    extension: str
    worksheet_count: int
    worksheets: List[Worksheet] = field(default_factory=list)

    @property
    def sheet_names(self) -> List[str]:
        return [ws.name for ws in self.worksheets]


def _check_path(path: str) -> str:
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return ext


def _engine_for(ext: str):
    return "openpyxl" if ext == ".xlsx" else None


def open_excel(path: str) -> ExcelFile:
    """Inspect an Excel file and return its worksheet count and names."""
    ext = _check_path(path)
    try:
        with pd.ExcelFile(path, engine=_engine_for(ext)) as xf:
            names = list(xf.sheet_names)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库。") from exc
    if not names:
        raise ValueError("该文件不包含任何工作表。")
    worksheets = [Worksheet(name=n, index=i) for i, n in enumerate(names)]
    return ExcelFile(file_path=path, extension=ext,
                     worksheet_count=len(names), worksheets=worksheets)


def read_worksheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """Read one or more worksheets into DataFrames keyed by worksheet name."""
    ext = _check_path(path)
    result: Dict[str, pd.DataFrame] = {}
    try:
        with pd.ExcelFile(path, engine=_engine_for(ext)) as xf:
            for name in sheet_names:
                if name not in xf.sheet_names:
                    raise ValueError(f"工作表 '{name}' 不存在。")
                df = xf.parse(name)
                df = df.dropna(how="all").dropna(axis=1, how="all")
                df.columns = [str(c).strip() for c in df.columns]
                result[name] = df.reset_index(drop=True)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库。") from exc
    return result

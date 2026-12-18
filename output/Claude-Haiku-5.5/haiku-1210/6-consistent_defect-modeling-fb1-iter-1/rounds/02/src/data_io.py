"""数据输入输出模块：Excel读取、元数据解析、结果导出与JSON持久化。"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, Iterable, List, Sequence, Tuple

import pandas as pd

from .analysis import classify_data_type, is_categorical_field

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|\s]+')
MAX_SHEET_NAME_LENGTH = 31


def normalize_path(raw: str) -> str:
    """去除路径两端的空白与引号。"""
    return raw.strip().strip('"').strip("'")


def _ensure_parent_dir(path: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def validate_input_file(raw_path: str) -> str:
    """校验输入文件路径与格式，返回绝对路径。"""
    path = normalize_path(raw_path)
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise ValueError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path)


def list_sheet_names(path: str) -> List[str]:
    """列出 Excel 文件中的全部工作表名称。"""
    try:
        with pd.ExcelFile(path) as workbook:
            return [str(name) for name in workbook.sheet_names]
    except ImportError as exc:
        raise ValueError("缺少读取该Excel文件所需的引擎库（.xls 文件需要安装 xlrd）。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取Excel文件：{exc}") from exc


def read_worksheets(path: str, sheet_names: Sequence[str]) -> Dict[str, pd.DataFrame]:
    """读取指定的一个或多个工作表。"""
    if not sheet_names:
        raise ValueError("请至少选择一个工作表。")
    try:
        data = pd.read_excel(path, sheet_name=list(sheet_names))
    except ImportError as exc:
        raise ValueError("缺少读取该Excel文件所需的引擎库（.xls 文件需要安装 xlrd）。") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表失败：{exc}") from exc
    return {name: data[name] for name in sheet_names}


def build_metadata(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """解析字段元数据：字段名、数据类型、唯一值数量、缺失比例、是否分类字段。"""
    total = len(df)
    metadata = []
    for column in df.columns:
        series = df[column]
        metadata.append(
            {
                "name": str(column),
                "dataType": classify_data_type(series),
                "distinctValueCount": int(series.nunique(dropna=True)),
                "missingProportion": float(series.isna().mean()) if total else 0.0,
                "isCategorical": is_categorical_field(series),
            }
        )
    return metadata


def sanitize_sheet_name(name: Any, used: Iterable[str] = ()) -> str:
    """将任意值转换为合法的 Excel 工作表名（去除非法字符、限长、避免重名）。"""
    text = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    used_lower = {item.lower() for item in used}
    candidate = text
    index = 1
    while candidate.lower() in used_lower:
        suffix = f"_{index}"
        candidate = text[: MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def export_excel(sheets: Dict[str, pd.DataFrame], path: str) -> Dict[str, str]:
    """将多个数据集导出为一个 Excel 文件的多个工作表。

    返回 {原始名称: 实际工作表名称}，便于提示用户名称是否被调整。
    """
    if not sheets:
        raise ValueError("没有可导出的数据。")
    _ensure_parent_dir(path)
    mapping: Dict[str, str] = {}
    used: List[str] = []
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, df in sheets.items():
            sheet = sanitize_sheet_name(name, used)
            used.append(sheet)
            mapping[str(name)] = sheet
            df.to_excel(writer, sheet_name=sheet, index=False)
    return mapping


def export_csv(df: pd.DataFrame, path: str, delimiter: str = ",", encoding: str = "utf-8-sig") -> str:
    """导出单个 CSV 文件。"""
    _ensure_parent_dir(path)
    df.to_csv(path, sep=delimiter, encoding=encoding, index=False)
    return path


def export_csv_batch(
    sheets: Dict[str, pd.DataFrame], folder: str, delimiter: str = ",", encoding: str = "utf-8-sig"
) -> List[str]:
    """批量导出多个 CSV 文件到指定文件夹。"""
    if not sheets:
        raise ValueError("没有可导出的数据。")
    os.makedirs(folder, exist_ok=True)
    paths: List[str] = []
    used: set = set()
    for name, df in sheets.items():
        base = INVALID_FILENAME_CHARS.sub("_", str(name)).strip("_") or "data"
        candidate = base
        index = 1
        while candidate.lower() in used:
            candidate = f"{base}_{index}"
            index += 1
        used.add(candidate.lower())
        paths.append(export_csv(df, os.path.join(folder, candidate + ".csv"), delimiter, encoding))
    return paths


def save_table(df: pd.DataFrame, path: str, delimiter: str = ",", encoding: str = "utf-8-sig") -> str:
    """按扩展名保存表格（.xlsx 或 .csv）。"""
    extension = os.path.splitext(path)[1].lower()
    if extension == ".xlsx":
        _ensure_parent_dir(path)
        df.to_excel(path, index=False)
    elif extension == ".csv":
        export_csv(df, path, delimiter, encoding)
    else:
        raise ValueError("表格结果仅支持保存为 .xlsx 或 .csv 文件。")
    return path


def load_table(path: str) -> pd.DataFrame:
    """读取已保存的表格结果（.csv 或 .xlsx）。"""
    extension = os.path.splitext(path)[1].lower()
    try:
        if extension == ".csv":
            return pd.read_csv(path, encoding="utf-8-sig")
        if extension in SUPPORTED_EXTENSIONS:
            return pd.read_excel(path)
    except Exception as exc:
        raise ValueError(f"读取文件失败：{exc}") from exc
    raise ValueError("仅支持读取 .csv、.xlsx、.xls 表格文件。")


def ensure_parent_dir(path: str) -> None:
    _ensure_parent_dir(path)


def save_json(data: Any, path: str) -> str:
    """以 UTF-8 保存 JSON 文件。"""
    _ensure_parent_dir(path)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2, default=str)
    return path


def load_json(path: str) -> Any:
    """读取 JSON 文件。"""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError("JSON 文件格式不正确。") from exc
    except OSError as exc:
        raise ValueError(f"无法读取文件：{exc}") from exc

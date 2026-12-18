"""数据拆分（按分类字段）与导出（Excel / CSV，支持批量）。"""
import codecs
import os
import re
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence

import pandas as pd

from utils import OperationError

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
MAX_SHEET_NAME_LENGTH = 31


@dataclass
class SplitGroup:
    value: str        # 原始取值（字符串形式）
    sheetName: str    # 合法的 Excel 工作表名
    data: pd.DataFrame


def legal_sheet_name(value, existing: Sequence[str] = ()) -> str:
    """将取值转换为合法 Excel 工作表名：替换非法字符、限制 31 字符、避免重名。"""
    name = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = "空值"
    name = name[:MAX_SHEET_NAME_LENGTH]
    taken = {e.lower() for e in existing}
    candidate = name
    index = 1
    while candidate.lower() in taken:
        suffix = f"_{index}"
        candidate = name[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def safe_file_name(value) -> str:
    """将取值转换为合法文件名片段。"""
    name = re.sub(r'[\\/:*?"<>|]', "_", str(value)).strip()
    return name or "空值"


def split_by_field(df: pd.DataFrame, field: str) -> List[SplitGroup]:
    """按分类字段的取值拆分数据集。"""
    if field not in df.columns:
        raise OperationError(f"字段“{field}”不存在。")
    groups: List[SplitGroup] = []
    used_names: List[str] = []
    for key, part in df.groupby(field, sort=False, dropna=False):
        label = "缺失值" if pd.isna(key) else str(key)
        sheet = legal_sheet_name(label, used_names)
        used_names.append(sheet)
        groups.append(SplitGroup(value=label, sheetName=sheet, data=part.reset_index(drop=True)))
    if not groups:
        raise OperationError("拆分结果为空。")
    return groups


def _ensure_dir(path: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def _apply(formatter: Optional[Callable], df: pd.DataFrame) -> pd.DataFrame:
    return formatter(df) if formatter else df


def export_excel_single(groups: Sequence[SplitGroup], path: str, formatter: Optional[Callable] = None) -> str:
    """单个 Excel 文件，每个取值对应一个工作表。"""
    if not groups:
        raise OperationError("没有可导出的数据。")
    _ensure_dir(path)
    try:
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for group in groups:
                _apply(formatter, group.data).to_excel(writer, sheet_name=group.sheetName, index=False)
    except OSError as exc:
        raise OperationError(f"写入文件失败：{exc}")
    return path


def export_excel_separate(groups: Sequence[SplitGroup], out_dir: str, base_name: str,
                          formatter: Optional[Callable] = None) -> List[str]:
    """每个取值输出一个独立 Excel 文件，工作表名为合法的取值名称。"""
    if not groups:
        raise OperationError("没有可导出的数据。")
    os.makedirs(out_dir, exist_ok=True)
    paths: List[str] = []
    for group in groups:
        path = os.path.join(out_dir, f"{base_name}_{safe_file_name(group.value)}.xlsx")
        try:
            with pd.ExcelWriter(path, engine="openpyxl") as writer:
                _apply(formatter, group.data).to_excel(writer, sheet_name=group.sheetName, index=False)
        except OSError as exc:
            raise OperationError(f"写入文件 {path} 失败：{exc}")
        paths.append(path)
    return paths


def export_csv_batch(groups: Sequence[SplitGroup], out_dir: str, base_name: str, delimiter: str,
                     encoding: str, formatter: Optional[Callable] = None) -> List[str]:
    """批量导出 CSV，每个取值一个文件。"""
    if not groups:
        raise OperationError("没有可导出的数据。")
    if not delimiter:
        raise OperationError("分隔符不能为空。")
    try:
        codecs.lookup(encoding)
    except LookupError:
        raise OperationError(f"不支持的编码：{encoding}")
    os.makedirs(out_dir, exist_ok=True)
    paths: List[str] = []
    for group in groups:
        path = os.path.join(out_dir, f"{base_name}_{safe_file_name(group.value)}.csv")
        try:
            _apply(formatter, group.data).to_csv(path, index=False, sep=delimiter, encoding=encoding)
        except OSError as exc:
            raise OperationError(f"写入文件 {path} 失败：{exc}")
        paths.append(path)
    return paths


def export_csv(df: pd.DataFrame, path: str, delimiter: str, encoding: str) -> str:
    """导出单个 CSV 文件。"""
    try:
        codecs.lookup(encoding)
    except LookupError:
        raise OperationError(f"不支持的编码：{encoding}")
    _ensure_dir(path)
    try:
        df.to_csv(path, index=False, sep=delimiter, encoding=encoding)
    except OSError as exc:
        raise OperationError(f"写入文件失败：{exc}")
    return path

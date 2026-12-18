"""核心数据结构（与领域模型对应的 dataclass）。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class Workbook:
    file_path: str
    format: str
    sheet_count: int


@dataclass
class TransformationConfig:
    mode: str
    key_field: str = ""
    value_field: str = ""
    delimiter: str = ","
    connector: str = ","
    prefix: str = ""
    suffix: str = ""
    text_marking_mode: str = "none"


@dataclass
class FormattingRule:
    decimal_places: Optional[int] = None
    percentage_format: bool = False
    scientific_notation: bool = False
    date_format: Optional[str] = None
    string_processing_mode: Optional[str] = None


@dataclass
class HistoryEntry:
    timestamp: str
    operation_type: str
    summary: str
